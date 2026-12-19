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


def server_gemini_key() -> str:
    """The owner's key from the environment (used for the owner/admin and as a fallback when
    SENSEI_SHARED_KEY=true). Regular users bring their own key."""
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def gemini_api_key() -> str:
    """Key for the current job: the acting user's key when one is set, else the server's."""
    from app.sensei.context import current_gemini_key

    return (current_gemini_key() or server_gemini_key()).strip()


def shared_key_enabled() -> bool:
    """Let users without their own key use the server's key (off by default)."""
    return _bool("SENSEI_SHARED_KEY", False)


def admin_emails() -> set:
    return {e.strip().lower() for e in (os.getenv("SENSEI_ADMIN_EMAILS") or "").split(",") if e.strip()}


def signup_code() -> str:
    """Optional invite code required to sign up. Empty = anyone can sign up."""
    return (os.getenv("SENSEI_SIGNUP_CODE") or "").strip()


def auto_index_enabled() -> bool:
    """Build the "Ask AI" search index right after each note (needs ~300 MB extra memory)."""
    return _bool("SENSEI_AUTO_INDEX", False)


def gemini_model() -> str:
    """Preferred Gemini model. Empty means: pick a Flash model automatically."""
    return (os.getenv("GEMINI_MODEL") or "").strip()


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


def app_url() -> str:
    """The site's public address (e.g. https://sensei.vercel.app), used in password-reset links."""
    return (os.getenv("SENSEI_APP_URL") or "").strip().rstrip("/")
