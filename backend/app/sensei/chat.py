"""Chat with a notebook's ticked sources, and the student's own notes.

No search index: Gemini reads the ticked sources whole (each line tagged with its source number and
time or page), so answers can cite exactly where something was said. Citations come back as
``[2 14:05]`` / ``[1 p.3]`` and are turned into clickable chips here.
"""

import logging
import re
import threading
from datetime import timedelta
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.db.engine import SessionLocal
from app.sensei import accounts, gemini, limits, models, sources
from app.sensei.context import acting_as
from app.sensei.http import fail, ok
from app.sensei.notebooks import NOT_FOUND, NeedKey, _guarded, _iso, _own, _touch, _user

logger = logging.getLogger(__name__)
router = APIRouter()

# Gemini reads about a million tokens; keep the sources well under that (about 4 characters a token).
MAX_SOURCE_CHARS = 1_500_000
HISTORY_TURNS = 10
MAX_NOTES_PER_NOTEBOOK = 200

CHAT_SYSTEM = """You are Sensei, a patient tutor. Answer the student's question using ONLY the numbered
sources below. If the sources don't cover it, say so briefly and suggest what to add; do not make things up.

Cite every fact right after the sentence it supports, in square brackets:
- a video moment: [2 14:05]
- a PDF page: [1 p.3]
- any other source: [3]
Several citations go in one bracket separated by semicolons: [1 02:10; 2 p.4]. Use the times and pages
written in the sources; never invent them.

Write clear Markdown: short paragraphs, lists or a small table when they help, $...$ for maths. Explain
like a good teacher: plain words first, then the details. Keep answers focused; no preamble."""

SUGGEST_PROMPT = """Suggest three short questions (under 12 words each) a student could ask to understand
these sources better. One per line, no numbering, no quotes."""


class Problem(Exception):
    pass


# ---------- building the request ----------

def _chosen_sources(db, notebook_id: str, user_id: str) -> List[models.Source]:
    rows = (db.query(models.Source)
            .filter_by(notebook_id=notebook_id, user_id=user_id, status="ready")
            .order_by(models.Source.created_at.asc()).all())
    return [s for s in rows if s.selected]


def sources_block(chosen: List[models.Source]) -> str:
    """Every ticked source, numbered, trimmed evenly if together they are too long."""
    texts = [sources.source_text(s) for s in chosen]
    total = sum(len(t) for t in texts)
    if total > MAX_SOURCE_CHARS:
        share = MAX_SOURCE_CHARS / total
        texts = [t[: int(len(t) * share)] + "\n[…the rest was left out to fit]" for t in texts]
    parts = []
    for n, (src, text) in enumerate(zip(chosen, texts), start=1):
        kind = {"youtube": "video", "pdf": "PDF", "web": "web page", "text": "text"}[src.kind]
        parts.append(f"=== Source {n}: {src.title} ({kind}) ===\n{text}")
    return "\n\n".join(parts)


def _transcript(history: List[models.ChatMessage], question: str) -> str:
    lines = []
    for msg in history[-HISTORY_TURNS * 2:]:
        who = "Student" if msg.role == "user" else "Sensei"
        lines.append(f"{who}: {_strip_chips(msg.content)}")
    lines.append(f"Student: {question}")
    return "\n\n".join(lines)


# ---------- citations ----------

BRACKET = re.compile(r"\[([^\[\]\n]{1,120})\](?!\()")
ONE = re.compile(r"^\s*(?:source\s*)?(\d{1,2})(?:\s*[·,:@-]?\s*(?:(\d{1,2}:\d{2}(?::\d{2})?)|p(?:age)?\.?\s*(\d{1,4})))?\s*$",
                 re.IGNORECASE)
CHIP = re.compile(r"\[([^\]]*)\]\(#cite-\d+\)")


def _seconds(stamp: str) -> int:
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return total


def link_citations(text: str, chosen: List[models.Source]) -> Tuple[str, List[dict]]:
    """Turn ``[2 14:05]`` into ``[2 · 14:05](#cite-0)`` chips, and list where each one points."""
    citations: List[dict] = []

    def replace(match: re.Match) -> str:
        pieces = [ONE.match(p) for p in re.split(r"[;,](?=\s*(?:source\s*)?\d)", match.group(1))]
        if not pieces or any(p is None for p in pieces):
            return match.group(0)
        chips = []
        for p in pieces:
            n = int(p.group(1))
            if not 1 <= n <= len(chosen):
                return match.group(0)
            src = chosen[n - 1]
            meta = models.loads(src.meta, {}) or {}
            cite = {"n": n, "source_id": src.id, "title": src.title, "kind": src.kind}
            label = str(n)
            if p.group(2) and src.kind == "youtube":
                cite.update(t=_seconds(p.group(2)), video_id=meta.get("video_id"))
                label += f" · {p.group(2)}"
            elif p.group(3) and src.kind == "pdf":
                cite["page"] = int(p.group(3))
                label += f" · p.{p.group(3)}"
            chips.append(f"[{label}](#cite-{len(citations)})")
            citations.append(cite)
        return " ".join(chips)

    return BRACKET.sub(replace, text), citations


def _strip_chips(text: str) -> str:
    """For the history sent back to Gemini: chips back into the plain bracket form."""
    return CHIP.sub(lambda m: f"[{m.group(1).replace(' · ', ' ')}]", text)


# ---------- chat ----------

def message_out(msg: models.ChatMessage) -> dict:
    return {"id": msg.id, "role": msg.role, "content": msg.content,
            "citations": models.loads(msg.citations, []) or [], "created_at": _iso(msg.created_at)}


def ask(user: accounts.User, notebook_id: str, question: str):
    question = question.strip()
    if not question:
        raise Problem("Type a question first.")
    db = SessionLocal()
    try:
        nb = _own(db, models.Notebook, notebook_id, user.id)
        if nb is None:
            return fail(NOT_FOUND, 404)
        chosen = _chosen_sources(db, nb.id, user.id)
        if not chosen:
            raise Problem("Tick at least one ready source to chat about.")
        limits.check_chat(user)
        key = accounts.gemini_key_for(user)
        if not key:
            raise NeedKey()
        history = (db.query(models.ChatMessage).filter_by(notebook_id=nb.id, user_id=user.id)
                   .order_by(models.ChatMessage.created_at.asc()).all())
        prompt = f"SOURCES\n\n{sources_block(chosen)}\n\nCONVERSATION\n\n{_transcript(history, question)}\n\nSensei:"
        try:
            with acting_as(user.id, key):
                # One attempt: the site's proxy gives up after a minute, so no long retry waits here.
                answer = gemini.generate_text([prompt], system=CHAT_SYSTEM, max_output_tokens=8192,
                                              temperature=0.3, attempts=1)
        except Exception as exc:
            logger.warning(f"[chat] {notebook_id}: {exc}")
            raise Problem(gemini.friendly_error(exc, "answering"))
        content, citations = link_citations(answer.strip(), chosen)
        asked_at = models.now()
        mine = models.ChatMessage(notebook_id=nb.id, user_id=user.id, role="user", content=question[:4000],
                                  created_at=asked_at)
        db.add(mine)
        db.flush()
        reply = models.ChatMessage(notebook_id=nb.id, user_id=user.id, role="assistant", content=content,
                                   citations=models.dumps(citations),
                                   created_at=asked_at + timedelta(milliseconds=1))  # always after the question
        db.add(reply)
        _touch(db, nb.id)
        db.commit()
        limits.record(user.id, "chat")
        if accounts.uses_shared_key(user):
            limits.record("*shared*", "chat")
        return ok({"question": message_out(mine), "answer": message_out(reply)})
    finally:
        db.close()


def _chat_guarded(fn):
    def run():
        try:
            return fn()
        except Problem as exc:
            return fail(str(exc), 400)
    return _guarded(run)


class AskBody(BaseModel):
    message: str = Field(..., max_length=4000)


@router.get("/notebooks/{notebook_id}/chat")
async def get_chat(notebook_id: str, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            if _own(db, models.Notebook, notebook_id, user.id) is None:
                return fail(NOT_FOUND, 404)
            rows = (db.query(models.ChatMessage).filter_by(notebook_id=notebook_id, user_id=user.id)
                    .order_by(models.ChatMessage.created_at.asc()).all())
            return ok([message_out(m) for m in rows])
        finally:
            db.close()
    return await run_in_threadpool(work)


@router.post("/notebooks/{notebook_id}/chat")
async def post_chat(notebook_id: str, body: AskBody, request: Request):
    user = _user(request)
    return await run_in_threadpool(_chat_guarded, lambda: ask(user, notebook_id, body.message))


@router.delete("/notebooks/{notebook_id}/chat")
async def clear_chat(notebook_id: str, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            if _own(db, models.Notebook, notebook_id, user.id) is None:
                return fail(NOT_FOUND, 404)
            db.query(models.ChatMessage).filter_by(notebook_id=notebook_id, user_id=user.id).delete()
            db.commit()
            return ok(None, msg="Chat cleared")
        finally:
            db.close()
    return await run_in_threadpool(work)


# Suggested questions, remembered per set of ticked sources so they cost one Gemini call per change.
_suggestions: Dict[str, List[str]] = {}
_suggest_lock = threading.Lock()


def suggest(user: accounts.User, notebook_id: str):
    db = SessionLocal()
    try:
        if _own(db, models.Notebook, notebook_id, user.id) is None:
            return fail(NOT_FOUND, 404)
        chosen = _chosen_sources(db, notebook_id, user.id)
        key = accounts.gemini_key_for(user)
        if not chosen or not key:
            return ok([])
        cache_key = user.id + ":" + ",".join(sorted(s.id for s in chosen))
        with _suggest_lock:
            if cache_key in _suggestions:
                return ok(_suggestions[cache_key])
        # A short look at each source is enough to suggest good questions.
        block = "\n\n".join(f"=== {s.title} ===\n{sources.source_text(s, max_chars=6000)}" for s in chosen[:5])
        try:
            with acting_as(user.id, key):
                text = gemini.generate_text([f"{SUGGEST_PROMPT}\n\n{block}"], max_output_tokens=300,
                                            temperature=0.6, attempts=1)
        except Exception as exc:
            logger.info(f"[chat] suggestions skipped: {exc}")
            return ok([])
        questions = [re.sub(r"^[\s\-*\d.)]+", "", line).strip().strip('"') for line in text.splitlines()]
        questions = [q[:120] for q in questions if 8 <= len(q) <= 160][:3]
        with _suggest_lock:
            if len(_suggestions) > 2000:
                _suggestions.clear()
            _suggestions[cache_key] = questions
        return ok(questions)
    finally:
        db.close()


@router.get("/notebooks/{notebook_id}/chat/suggestions")
async def get_suggestions(notebook_id: str, request: Request):
    user = _user(request)
    return await run_in_threadpool(suggest, user, notebook_id)


# ---------- my notes ----------

class NoteBody(BaseModel):
    title: Optional[str] = Field(None, max_length=300)
    body: Optional[str] = Field(None, max_length=100_000)


def note_out(note: models.UserNote) -> dict:
    return {"id": note.id, "notebook_id": note.notebook_id, "title": note.title, "body": note.body,
            "created_at": _iso(note.created_at), "updated_at": _iso(note.updated_at)}


@router.get("/notebooks/{notebook_id}/notes")
async def list_notes(notebook_id: str, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            if _own(db, models.Notebook, notebook_id, user.id) is None:
                return fail(NOT_FOUND, 404)
            rows = (db.query(models.UserNote).filter_by(notebook_id=notebook_id, user_id=user.id)
                    .order_by(models.UserNote.updated_at.desc()).all())
            return ok([note_out(n) for n in rows])
        finally:
            db.close()
    return await run_in_threadpool(work)


@router.post("/notebooks/{notebook_id}/notes")
async def create_note(notebook_id: str, body: NoteBody, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            if _own(db, models.Notebook, notebook_id, user.id) is None:
                return fail(NOT_FOUND, 404)
            if db.query(models.UserNote).filter_by(notebook_id=notebook_id).count() >= MAX_NOTES_PER_NOTEBOOK:
                return fail(f"A notebook can hold {MAX_NOTES_PER_NOTEBOOK} notes. Delete some first.", 400)
            note = models.UserNote(notebook_id=notebook_id, user_id=user.id,
                                   title=(body.title or "").strip() or "Untitled note", body=body.body or "")
            db.add(note)
            _touch(db, notebook_id)
            db.commit()
            return ok(note_out(note), msg="Saved to your notes")
        finally:
            db.close()
    return await run_in_threadpool(work)


@router.patch("/notes/{note_id}")
async def update_note(note_id: str, body: NoteBody, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            note = _own(db, models.UserNote, note_id, user.id)
            if note is None:
                return fail(NOT_FOUND, 404)
            if body.title is not None:
                note.title = body.title.strip() or "Untitled note"
            if body.body is not None:
                note.body = body.body
            note.updated_at = models.now()
            db.commit()
            return ok(note_out(note))
        finally:
            db.close()
    return await run_in_threadpool(work)


@router.delete("/notes/{note_id}")
async def delete_note(note_id: str, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            note = _own(db, models.UserNote, note_id, user.id)
            if note is None:
                return fail(NOT_FOUND, 404)
            db.delete(note)
            db.commit()
            return ok(None, msg="Note deleted")
        finally:
            db.close()
    return await run_in_threadpool(work)
