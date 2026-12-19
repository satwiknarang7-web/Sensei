"""Limits that protect the owner's free server, database and Gemini key.

Defaults are the "moderate" set from the plan. The owner can change any of them from the dashboard;
changes are stored in sensei_app_settings. Owners (SENSEI_ADMIN_EMAILS) are exempt from the per-student
limits, but not from rate limits.
"""

import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import func

from app.db.engine import SessionLocal
from app.sensei import models

# name -> (default, minimum, maximum, description)
LIMITS: Dict[str, tuple] = {
    "max_accounts": (200, 1, 100000, "Accounts on the site (sign-up closes when reached)"),
    "max_notebooks": (20, 1, 1000, "Notebooks per student"),
    "max_sources_per_notebook": (10, 1, 100, "Sources per notebook"),
    "max_video_minutes": (120, 5, 600, "Longest YouTube video, in minutes"),
    "daily_generations": (10, 1, 1000, "Sources added and study tools run, per student per day"),
    "daily_chat_messages": (100, 1, 10000, "Chat messages per student per day"),
    "max_pdf_mb": (4, 1, 4, "Largest PDF, in MB (Vercel forwards at most 4.5 MB)"),
    "max_pdf_pages": (100, 1, 1000, "Most pages in a PDF"),
    "max_text_chars": (200000, 1000, 2000000, "Longest pasted text or web page, in characters"),
    "max_storage_mb": (50, 1, 10000, "Storage per student, in MB"),
    "concurrent_videos": (2, 1, 8, "Videos processed at once (others wait in the queue)"),
    "shared_key_daily_generations": (0, 0, 100000, "Generations a day on your server key for everyone combined (0 = off)"),
}

SIGNUP_MODES = ("open", "invite", "closed")

_cache: Dict[str, Any] = {}
_cache_at = 0.0
_lock = threading.Lock()
CACHE_SECONDS = 10


class LimitReached(Exception):
    """Raised when a student hits a limit. The message is shown to them as is."""


def _load() -> Dict[str, Any]:
    global _cache, _cache_at
    with _lock:
        if _cache and time.time() - _cache_at < CACHE_SECONDS:
            return _cache
        db = SessionLocal()
        try:
            rows = db.query(models.AppSetting).all()
            _cache = {r.key: models.loads(r.value) for r in rows}
        finally:
            db.close()
        _cache_at = time.time()
        return _cache


def get(name: str) -> int:
    default, low, high, _ = LIMITS[name]
    value = _load().get(f"limit.{name}", default)
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def all_limits() -> list:
    return [
        {"name": name, "value": get(name), "default": d, "min": lo, "max": hi, "description": desc}
        for name, (d, lo, hi, desc) in LIMITS.items()
    ]


def signup_mode() -> str:
    mode = _load().get("signup_mode", "open")
    return mode if mode in SIGNUP_MODES else "open"


def save(values: Dict[str, Any]) -> None:
    """Save owner changes. Unknown names are refused; numbers are clamped to their allowed range."""
    global _cache_at
    db = SessionLocal()
    try:
        for name, value in values.items():
            if name == "signup_mode":
                if value not in SIGNUP_MODES:
                    raise ValueError("Sign-up must be open, invite or closed")
                key, stored = "signup_mode", value
            elif name in LIMITS:
                _, low, high, _ = LIMITS[name]
                try:
                    number = int(value)
                except (TypeError, ValueError):
                    raise ValueError(f"{name} must be a whole number")
                key, stored = f"limit.{name}", max(low, min(high, number))
            else:
                raise ValueError(f"Unknown setting: {name}")
            row = db.get(models.AppSetting, key)
            if row is None:
                db.add(models.AppSetting(key=key, value=models.dumps(stored)))
            else:
                row.value = models.dumps(stored)
                row.updated_at = models.now()
        db.commit()
    finally:
        db.close()
    _cache_at = 0.0


# ---------- checks ----------

def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def used_today(user_id: str, kind: str) -> int:
    db = SessionLocal()
    try:
        total = (db.query(func.coalesce(func.sum(models.UsageEvent.units), 0))
                 .filter_by(user_id=user_id, kind=kind, day=today()).scalar())
        return int(total or 0)
    finally:
        db.close()


def record(user_id: str, kind: str, units: int = 1) -> None:
    db = SessionLocal()
    try:
        db.add(models.UsageEvent(user_id=user_id, kind=kind, day=today(), units=units))
        db.commit()
    finally:
        db.close()


def _daily(user, kind: str, limit_name: str, what: str) -> None:
    if user.is_admin:
        return
    limit = get(limit_name)
    if used_today(user.id, kind) >= limit:
        raise LimitReached(f"You've reached today's limit of {limit} {what}. It resets at midnight UTC.")


def check_generation(user) -> None:
    """Adding a source or running a study tool."""
    _daily(user, "generation", "daily_generations", "new sources and study tools")


def check_chat(user) -> None:
    _daily(user, "chat", "daily_chat_messages", "chat messages")


def check_new_notebook(user) -> None:
    if user.is_admin:
        return
    db = SessionLocal()
    try:
        count = db.query(models.Notebook).filter_by(user_id=user.id).count()
    finally:
        db.close()
    limit = get("max_notebooks")
    if count >= limit:
        raise LimitReached(f"You can have up to {limit} notebooks. Delete one to make a new one.")


def check_new_source(user, notebook_id: str, extra_bytes: int = 0) -> None:
    if user.is_admin:
        return
    db = SessionLocal()
    try:
        count = (db.query(models.Source)
                 .filter(models.Source.notebook_id == notebook_id, models.Source.status != "cancelled").count())
    finally:
        db.close()
    limit = get("max_sources_per_notebook")
    if count >= limit:
        raise LimitReached(f"A notebook can hold up to {limit} sources. Remove one or start a new notebook.")
    check_storage(user, extra_bytes)


def storage_used(user_id: str) -> int:
    db = SessionLocal()
    try:
        sources = (db.query(func.coalesce(func.sum(models.Source.size_bytes), 0))
                   .filter_by(user_id=user_id).scalar())
        figures = (db.query(func.coalesce(func.sum(func.length(models.Figure.data)), 0))
                   .filter_by(user_id=user_id).scalar())
        return int(sources or 0) + int(figures or 0)
    finally:
        db.close()


def check_storage(user, extra_bytes: int = 0) -> None:
    if user.is_admin:
        return
    limit_mb = get("max_storage_mb")
    if storage_used(user.id) + extra_bytes > limit_mb * 1024 * 1024:
        raise LimitReached(f"You've used your {limit_mb} MB of storage. Delete some sources or notebooks to free space.")


def check_video_length(user, duration_seconds: Optional[float]) -> None:
    if user.is_admin or not duration_seconds:
        return
    limit = get("max_video_minutes")
    if duration_seconds > limit * 60:
        raise LimitReached(f"Videos can be up to {limit} minutes long; this one is {round(duration_seconds / 60)} minutes.")


def check_text_length(user, chars: int) -> None:
    if user.is_admin:
        return
    limit = get("max_text_chars")
    if chars > limit:
        raise LimitReached(f"That's {chars:,} characters; the limit is {limit:,}. Try a shorter piece.")


def check_pdf(user, size_bytes: int, pages: int) -> None:
    limit_mb = get("max_pdf_mb")
    if size_bytes > limit_mb * 1024 * 1024:  # applies to owners too: the proxy can't carry more
        raise LimitReached(f"PDFs can be up to {limit_mb} MB.")
    if not user.is_admin and pages > get("max_pdf_pages"):
        raise LimitReached(f"PDFs can have up to {get('max_pdf_pages')} pages; this one has {pages}.")


def usage_summary(user) -> dict:
    return {
        "generations_today": used_today(user.id, "generation"),
        "generations_limit": get("daily_generations"),
        "chat_today": used_today(user.id, "chat"),
        "chat_limit": get("daily_chat_messages"),
        "storage_bytes": storage_used(user.id),
        "storage_limit_bytes": get("max_storage_mb") * 1024 * 1024,
        "unlimited": bool(user.is_admin),
    }
