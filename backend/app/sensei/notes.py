"""Study notes from the ticked sources, with the videos' own diagrams placed next to the explanation."""

import re
from typing import Dict, List

from app.db.engine import SessionLocal
from app.sensei import accounts, gemini, jobs, models
from app.sensei.context import acting_as
from app.sensei.frames import Figure
from app.sensei.markers import figure_prompt_block, replace_figure_markers, youtube_link
from app.sensei.prompts import NOTES_PROMPT, NOTES_TIME_RULE
from app.sensei.sources import fmt_time, source_text
from app.utils.logger import get_logger

logger = get_logger(__name__)

MAX_INPUT_CHARS = 1_500_000  # well inside Gemini's context; very large notebooks are trimmed per source
CONTENT_MARKER = re.compile(r"\s*\*?Content-\[(?:(\d+)@)?(\d{1,2}:\d{2}(?::\d{2})?)\]\*?")
KINDS = {"youtube": "YouTube video", "pdf": "PDF", "web": "web page", "text": "pasted text"}


def _seconds(stamp: str) -> int:
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return total


def replace_time_markers(markdown: str, video_ids: Dict[int, str]) -> str:
    """`## Topic *Content-[1@04:16]` becomes the heading plus a "watch from" link on the next line.
    (The link isn't put in the heading, so table-of-contents anchors keep matching.)"""
    out = []
    for line in markdown.splitlines():
        m = CONTENT_MARKER.search(line) if line.lstrip().startswith("#") else None
        if not m:
            out.append(CONTENT_MARKER.sub("", line))
            continue
        number = int(m.group(1)) if m.group(1) else (min(video_ids) if video_ids else 0)
        out.append(CONTENT_MARKER.sub("", line).rstrip())
        video_id = video_ids.get(number)
        if video_id:
            stamp = m.group(2)
            out.append("")
            out.append(f"[▶ Watch from {stamp}]({youtube_link(video_id, _seconds(stamp))})")
    return "\n".join(out)


def _figures_for(db, sources: List[models.Source]) -> List[Figure]:
    """Figures of every video source, renumbered so ids are unique across videos."""
    figures: List[Figure] = []
    for src in sources:
        if src.kind != "youtube":
            continue
        video_id = models.loads(src.meta, {}).get("video_id")
        rows = db.query(models.Figure).filter_by(source_id=src.id).order_by(models.Figure.t.asc()).all()
        for row in rows:
            info = models.loads(row.info, {}) or {}
            figures.append(Figure(
                id=f"f_{len(figures) + 1:03d}", t=row.t, type=info.get("type", "diagram"),
                description=info.get("description", ""), on_screen_text=info.get("on_screen_text", ""),
                importance=info.get("importance", "medium"), caption=row.caption or "",
                image_url=f"/api/figures/{row.id}" if row.data else None, video_id=video_id,
            ))
    return figures


def build_prompt(sources: List[models.Source], figures: List[Figure]) -> str:
    per_source = MAX_INPUT_CHARS // max(1, len(sources))
    blocks = []
    for n, src in enumerate(sources, start=1):
        extra = f", {fmt_time(src.duration_seconds)} long" if src.kind == "youtube" and src.duration_seconds else ""
        blocks.append(f"=== Source {n}: {src.title} ({KINDS.get(src.kind, src.kind)}{extra}) ===\n"
                      f"{source_text(src, per_source)}\n=== End of source {n} ===")
    has_video = any(s.kind == "youtube" for s in sources)
    return NOTES_PROMPT.format(sources="\n\n".join(blocks), time_rule=NOTES_TIME_RULE if has_video else "",
                               figures=figure_prompt_block(figures))


def _set(output_id: str, **fields) -> None:
    db = SessionLocal()
    try:
        out = db.get(models.Output, output_id)
        if out is None:
            raise jobs.JobCancelled()
        for k, v in fields.items():
            setattr(out, k, v)
        db.commit()
    finally:
        db.close()


def make_notes(job_id: str, output_id: str, user_id: str) -> None:
    user = accounts.get_user(user_id)
    if user is None:
        raise jobs.JobCancelled()
    db = SessionLocal()
    try:
        out = db.get(models.Output, output_id)
        if out is None:
            raise jobs.JobCancelled()
        wanted = models.loads(out.source_ids, [])
        rows = db.query(models.Source).filter(models.Source.id.in_(wanted), models.Source.user_id == user_id).all()
        order = {sid: i for i, sid in enumerate(wanted)}
        sources = sorted((s for s in rows if s.status == "ready"), key=lambda s: order.get(s.id, 0))
        figures = _figures_for(db, sources)
        for s in sources:
            db.expunge(s)
    finally:
        db.close()

    if not sources:
        _set(output_id, status="failed", error="None of the chosen sources are ready.")
        return
    _set(output_id, status="processing")
    try:
        with acting_as(user.id, accounts.gemini_key_for(user)):
            markdown = gemini.generate_text([build_prompt(sources, figures)])
    except jobs.JobCancelled:
        raise
    except Exception as exc:
        logger.exception(f"[notes] {output_id} failed")
        _set(output_id, status="failed", error=gemini.friendly_error(exc, "writing these notes"))
        raise
    jobs.check_cancelled(job_id)

    markdown = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", markdown.strip())
    video_ids = {n: models.loads(s.meta, {}).get("video_id") for n, s in enumerate(sources, start=1)
                 if s.kind == "youtube"}
    markdown = replace_time_markers(markdown, {k: v for k, v in video_ids.items() if v})
    markdown = replace_figure_markers(markdown, figures)
    title = next((line[2:].strip() for line in markdown.splitlines() if line.startswith("# ")), "")
    _set(output_id, status="ready", content=markdown, error=None,
         title=(title or f"Study notes: {sources[0].title}")[:300])


def register() -> None:
    jobs.register("output.notes", "light", make_notes)
