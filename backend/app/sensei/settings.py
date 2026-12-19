"""Environment-driven settings for Sensei features."""

import os


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def gemini_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def gemini_model() -> str:
    """Preferred Gemini model. Empty means: pick a Flash model automatically."""
    return (os.getenv("GEMINI_MODEL") or "").strip()


def access_token() -> str:
    """Password that protects the API. Empty disables the check (local use)."""
    return (os.getenv("SENSEI_ACCESS_TOKEN") or "").strip()


def watch_enabled() -> bool:
    return _bool("SENSEI_WATCH_ENABLED", True) and bool(gemini_api_key())


def frame_check_enabled() -> bool:
    return _bool("SENSEI_FRAME_CHECK", True)


def watch_part_seconds() -> int:
    """Length of each video part sent to Gemini (keeps requests under free-tier token limits)."""
    return max(300, _int("SENSEI_WATCH_PART_SECONDS", 1800))


def daily_video_limit_seconds() -> int:
    """Free tier allows 8 hours of YouTube video per day."""
    return _int("SENSEI_DAILY_VIDEO_LIMIT_SECONDS", 8 * 3600)


def max_figures() -> int:
    return max(1, _int("SENSEI_MAX_FIGURES", 40))
