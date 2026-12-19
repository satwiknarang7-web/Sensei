"""One-time move of Sensei v1 notes into v2 notebooks.

Each v1 note (note_results/<task_id>.json, owned via sensei_task_owners) becomes a notebook holding one
YouTube source (with its transcript) and one "Study notes" output. v1 diagram images stay where they are
(static/screenshots, restored from Neon at startup) and keep working.
"""

import json
import os
from pathlib import Path

from app.db.engine import SessionLocal
from app.sensei import models
from app.utils.logger import get_logger

logger = get_logger(__name__)

FLAG = "migrated_v1_notes"


def _note_dir() -> Path:
    return Path(os.getenv("NOTE_OUTPUT_DIR", "note_results"))


def _segments(transcript: dict) -> list:
    out = []
    for seg in (transcript or {}).get("segments") or []:
        try:
            out.append({"start": float(seg.get("start") or 0), "end": float(seg.get("end") or 0),
                        "text": str(seg.get("text") or "")})
        except (TypeError, ValueError, AttributeError):
            continue
    return out


def migrate_one(db, task_id: str, user_id: str, note_dir: Path) -> bool:
    path = note_dir / f"{task_id}.json"
    if not path.is_file():
        return False
    try:
        note = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning(f"[migrate] unreadable v1 note {task_id}")
        return False
    markdown = note.get("markdown")
    if isinstance(markdown, list):  # very old notes kept versions
        markdown = (markdown[-1] or {}).get("content", "") if markdown else ""
    if not isinstance(markdown, str) or not markdown.strip():
        return False
    meta = note.get("audio_meta") or {}
    title = (meta.get("title") or "Untitled video").strip()[:200]
    video_id = meta.get("video_id") or ""
    platform = meta.get("platform") or "youtube"
    url = f"https://www.youtube.com/watch?v={video_id}" if platform == "youtube" and video_id else None
    segments = _segments(note.get("transcript") or {})
    if video_id:
        from app.sensei.notes import replace_time_markers

        markdown = replace_time_markers(markdown, {1: video_id})  # v1 kept "*Content-[04:16]" markers raw

    notebook = models.Notebook(user_id=user_id, title=title, emoji="📘")
    db.add(notebook)
    db.flush()
    content = models.dumps({"segments": segments, "sections": [], "language": (note.get("transcript") or {}).get("language")})
    source = models.Source(
        notebook_id=notebook.id, user_id=user_id, kind="youtube" if platform == "youtube" else "text",
        title=title, url=url, status="ready",
        duration_seconds=int(meta.get("duration") or 0) or None,
        content=content,
        meta=models.dumps({"video_id": video_id, "cover": meta.get("cover_url"), "migrated_from": task_id}),
        size_bytes=len(content.encode("utf-8")),
    )
    db.add(source)
    db.flush()
    db.add(models.Output(notebook_id=notebook.id, user_id=user_id, kind="notes", title=f"Study notes: {title}"[:300],
                         source_ids=models.dumps([source.id]), status="ready", content=markdown))
    return True


def run_once() -> int:
    """Move v1 notes once. Safe to call on every start."""
    from app.sensei.accounts import SenseiTaskOwner

    db = SessionLocal()
    try:
        if db.get(models.AppSetting, FLAG):
            return 0
        note_dir = _note_dir()
        moved = 0
        for owner in db.query(SenseiTaskOwner).order_by(SenseiTaskOwner.created_at.asc()).all():
            try:
                if migrate_one(db, owner.task_id, owner.user_id, note_dir):
                    db.commit()  # one note at a time, so a bad note can't undo the others
                    moved += 1
            except Exception as exc:
                db.rollback()
                logger.error(f"[migrate] v1 note {owner.task_id} failed: {exc}")
        db.add(models.AppSetting(key=FLAG, value=models.dumps({"moved": moved})))
        db.commit()
        logger.info(f"[migrate] moved {moved} v1 notes into notebooks")
        return moved
    finally:
        db.close()
