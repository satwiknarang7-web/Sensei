"""Daily counter for YouTube video seconds sent to Gemini (free tier: 8 h/day per key).

Counted per user, since each user has their own Gemini key. Stored in
config/sensei_usage.json, which file_sync keeps in the database. The free tier's
day resets at midnight Pacific time.
"""

import json
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.sensei import settings
from app.sensei.context import current_user_id

USAGE_FILE = Path("config/sensei_usage.json")
_lock = threading.Lock()


class DailyVideoLimitReached(RuntimeError):
    pass


def _today() -> str:
    return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def _load() -> dict:
    try:
        return json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _who(user_id=None) -> str:
    return user_id or current_user_id() or "server"


def used_today(user_id=None) -> int:
    day = _load().get(_today(), {})
    return int(day.get(_who(user_id), 0)) if isinstance(day, dict) else 0


def check_and_add(seconds: int) -> None:
    """Reserve ``seconds`` of today's allowance or raise DailyVideoLimitReached."""
    limit = settings.daily_video_limit_seconds()
    with _lock:
        data = _load()
        today = _today()
        day = data.get(today, {})
        if not isinstance(day, dict):
            day = {}
        who = _who()
        used = int(day.get(who, 0))
        if limit > 0 and used + max(0, seconds) > limit:
            raise DailyVideoLimitReached(
                f"Today's free Gemini video allowance is used up ({used // 60} of {limit // 60} minutes). "
                "It resets at midnight Pacific time."
            )
        day[who] = used + max(0, seconds)
        data = {today: day}  # keep only today
        USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
        USAGE_FILE.write_text(json.dumps(data), encoding="utf-8")
