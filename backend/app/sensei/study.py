"""Flashcards, quizzes and mind maps from the ticked sources.

Gemini returns structured JSON (checked against the schemas below). Each card, question and topic may
name where it came from ("2 14:05", "1 p.3"); that is resolved to the source here, so the page can open
the video at that second or the PDF at that page.
"""

import json
from typing import List, Optional

from pydantic import BaseModel, Field

from app.db.engine import SessionLocal
from app.sensei import accounts, gemini, jobs, models
from app.sensei.chat import link_citations, sources_block
from app.sensei.context import acting_as
from app.utils.logger import get_logger

logger = get_logger(__name__)

KINDS = ("flashcards", "quiz", "mindmap")
LABELS = {"notes": "Study notes", "flashcards": "Flashcards", "quiz": "Quiz", "mindmap": "Mind map"}
MAX_PROGRESS_BYTES = 50_000


# ---------- what Gemini must return ----------

class Card(BaseModel):
    front: str = Field(description="A question or term, short")
    back: str = Field(description="The answer, one to three sentences")
    cite: str = Field("", description='Where it comes from: "2 14:05" (source 2 at 14:05), "1 p.3" or "3"')


class FlashcardSet(BaseModel):
    title: str
    cards: List[Card]


class Question(BaseModel):
    question: str
    choices: List[str] = Field(description="Exactly four answers")
    answer: int = Field(description="Index (0-3) of the correct choice")
    explanation: str = Field(description="Why the answer is right, and why a tempting wrong one is wrong")
    cite: str = ""


class QuizSet(BaseModel):
    title: str
    questions: List[Question]


class Subtopic(BaseModel):
    label: str
    points: List[str] = Field(description="Two to four very short facts")
    cite: str = ""


class Topic(BaseModel):
    label: str
    subtopics: List[Subtopic]
    cite: str = ""


class MindMap(BaseModel):
    title: str
    topics: List[Topic]


RULES = """Use only what is in the sources below; never add outside facts. Write in the language of the sources.
For "cite", give the source number and, for a video, the mm:ss where it is explained (like "2 14:05"); for a
PDF, the page (like "1 p.3"); otherwise just the number. Use LaTeX between $...$ for maths."""

PROMPTS = {
    "flashcards": """Make 15 to 25 flashcards for a student revising these sources. Cover the key ideas,
definitions, formulas and cause-and-effect links, in the order they are taught. Fronts are short questions or
terms; backs are clear answers a student can check themselves against. No duplicates.
{rules}
{avoid}
{sources}""",
    "quiz": """Write a 10-question multiple-choice quiz testing understanding (not trivia) of these sources.
Each question has exactly four plausible choices with one correct answer; vary which position is correct.
Mix recall, application and "why" questions, from easy to harder.
{rules}
{avoid}
{sources}""",
    "mindmap": """Make a mind map of these sources: a short title, 4 to 7 main topics, each with 2 to 5
subtopics, each with 2 to 4 very short points (a few words each). Labels are at most 5 words.
{rules}
{sources}""",
}
SCHEMAS = {"flashcards": FlashcardSet, "quiz": QuizSet, "mindmap": MindMap}


def _cite(raw: str, chosen: List[models.Source]) -> Optional[dict]:
    raw = (raw or "").strip().strip("[]")
    if not raw:
        return None
    _text, cites = link_citations(f"[{raw}]", chosen)
    return cites[0] if cites else None


def to_content(kind: str, result: BaseModel, chosen: List[models.Source]) -> dict:
    """The JSON stored for the page: tidy, and with citations resolved to their source."""
    if kind == "flashcards":
        cards = [{"front": c.front.strip(), "back": c.back.strip(), "cite": _cite(c.cite, chosen)}
                 for c in result.cards if c.front.strip() and c.back.strip()]
        if not cards:
            raise ValueError("no cards")
        return {"cards": cards[:60]}
    if kind == "quiz":
        questions = []
        for q in result.questions:
            choices = [c.strip() for c in q.choices if c.strip()][:6]
            if len(choices) < 2 or not 0 <= q.answer < len(choices):
                continue
            questions.append({"question": q.question.strip(), "choices": choices, "answer": q.answer,
                              "explanation": q.explanation.strip(), "cite": _cite(q.cite, chosen)})
        if not questions:
            raise ValueError("no questions")
        return {"questions": questions[:30]}
    topics = [{"label": t.label.strip(), "cite": _cite(t.cite, chosen),
               "subtopics": [{"label": s.label.strip(), "points": [p.strip() for p in s.points if p.strip()][:6],
                              "cite": _cite(s.cite, chosen)} for s in t.subtopics if s.label.strip()][:8]}
              for t in result.topics if t.label.strip()]
    if not topics:
        raise ValueError("no topics")
    return {"title": result.title.strip(), "topics": topics[:10]}


def _avoid_block(db, out: models.Output) -> str:
    """For a new quiz or deck in the same notebook: don't repeat what the earlier ones asked."""
    earlier = (db.query(models.Output)
               .filter(models.Output.notebook_id == out.notebook_id, models.Output.kind == out.kind,
                       models.Output.status == "ready", models.Output.id != out.id)
               .order_by(models.Output.created_at.desc()).limit(3).all())
    asked = []
    for o in earlier:
        data = models.loads(o.content, {}) or {}
        asked += [item.get("question") or item.get("front") for item in data.get("questions", data.get("cards", []))]
    asked = [a for a in asked if a][:60]
    if not asked:
        return ""
    return "The student has already seen these; ask about other things or from a new angle:\n- " + "\n- ".join(asked)


def make_study(job_id: str, output_id: str, user_id: str) -> None:
    user = accounts.get_user(user_id)
    if user is None:
        raise jobs.JobCancelled()
    db = SessionLocal()
    try:
        out = db.get(models.Output, output_id)
        if out is None:
            raise jobs.JobCancelled()
        kind = out.kind
        wanted = models.loads(out.source_ids, [])
        rows = db.query(models.Source).filter(models.Source.id.in_(wanted), models.Source.user_id == user_id).all()
        order = {sid: i for i, sid in enumerate(wanted)}
        chosen = sorted((s for s in rows if s.status == "ready"), key=lambda s: order.get(s.id, 0))
        avoid = _avoid_block(db, out) if kind != "mindmap" else ""
        for s in chosen:
            db.expunge(s)
    finally:
        db.close()

    if not chosen:
        _set(output_id, status="failed", error="None of the chosen sources are ready.")
        return
    _set(output_id, status="processing")
    prompt = PROMPTS[kind].format(rules=RULES, avoid=avoid, sources=sources_block(chosen))
    what = {"flashcards": "making these flashcards", "quiz": "writing this quiz", "mindmap": "drawing this mind map"}[kind]
    try:
        with acting_as(user.id, accounts.gemini_key_for(user)):
            result = gemini.generate_json([prompt], SCHEMAS[kind], max_output_tokens=16384, attempts=3)
        content = to_content(kind, result, chosen)
    except jobs.JobCancelled:
        raise
    except ValueError as exc:
        logger.warning(f"[study] {output_id} came back empty: {exc}")
        _set(output_id, status="failed", error="Gemini didn't find enough in these sources. Try ticking more of them.")
        raise
    except Exception as exc:
        logger.exception(f"[study] {output_id} failed")
        _set(output_id, status="failed", error=gemini.friendly_error(exc, what))
        raise
    jobs.check_cancelled(job_id)
    title = (getattr(result, "title", "") or "").strip()
    _set(output_id, status="ready", error=None, content=json.dumps(content, ensure_ascii=False),
         title=f"{LABELS[kind]}: {title}"[:300] if title else None)


def _set(output_id: str, **fields) -> None:
    db = SessionLocal()
    try:
        out = db.get(models.Output, output_id)
        if out is None:
            raise jobs.JobCancelled()
        for k, v in fields.items():
            if v is not None or k == "error":
                setattr(out, k, v)
        db.commit()
    finally:
        db.close()


def register() -> None:
    for kind in KINDS:
        jobs.register(f"output.{kind}", "light", make_study)
