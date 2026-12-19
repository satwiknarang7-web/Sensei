"""Small status endpoint for the Sensei UI."""

from fastapi import APIRouter

from app.sensei import settings, usage
from app.utils.response import ResponseWrapper as R

router = APIRouter()


@router.get("/sensei/status")
def sensei_status():
    model = None
    if settings.gemini_api_key():
        try:
            from app.sensei.gemini import resolve_model
            model = resolve_model()
        except Exception:
            model = None
    return R.success({
        "gemini_configured": bool(settings.gemini_api_key()),
        "gemini_model": model,
        "watch_enabled": settings.watch_enabled(),
        "password_required": bool(settings.access_token()),
        "video_seconds_used_today": usage.used_today(),
        "daily_video_limit_seconds": settings.daily_video_limit_seconds(),
    })
