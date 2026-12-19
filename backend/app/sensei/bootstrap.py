"""Startup helpers: access password check and Gemini provider setup from env vars."""

import hmac
import os

from fastapi import Request
from starlette.responses import JSONResponse

from app.sensei import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Endpoints the frontend calls before the user has entered the password.
# image_proxy is loaded by <img> tags, which cannot send the password header.
PUBLIC_API_PATHS = {"/api/sys_check", "/api/sys_health", "/api/deploy_status", "/api/sensei/status", "/api/image_proxy"}


async def access_guard(request: Request, call_next):
    """Require the X-Sensei-Token header (or ?token=) on /api when SENSEI_ACCESS_TOKEN is set."""
    token = settings.access_token()
    path = request.url.path
    if token and request.method != "OPTIONS" and path.startswith("/api") and path not in PUBLIC_API_PATHS:
        supplied = request.headers.get("x-sensei-token") or request.query_params.get("token") or ""
        if not hmac.compare_digest(supplied.encode(), token.encode()):
            return JSONResponse(
                status_code=401,
                content={"code": 401, "msg": "Sensei access password required", "data": None},
            )
    return await call_next(request)


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "")
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def configure_gemini_provider() -> None:
    """If GEMINI_API_KEY is set, enable BiliNote's built-in Gemini provider and add the model."""
    key = settings.gemini_api_key()
    if not key:
        logger.info("[sensei] GEMINI_API_KEY not set; configure a provider in Settings instead")
        return
    from app.db.engine import get_db
    from app.db.models.models import Model
    from app.db.models.providers import Provider
    from app.sensei.gemini import resolve_model

    db = next(get_db())
    try:
        provider = db.query(Provider).filter_by(id="gemini").first()
        if provider is None:
            provider = Provider(
                id="gemini", name="Gemini", logo="Gemini", type="built-in", api_key=key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/", enabled=1,
            )
            db.add(provider)
        else:
            provider.api_key = key
            provider.enabled = 1
        db.commit()

        model_name = resolve_model()
        exists = db.query(Model).filter_by(provider_id="gemini", model_name=model_name).first()
        if not exists:
            db.add(Model(provider_id="gemini", model_name=model_name))
            db.commit()
        logger.info(f"[sensei] Gemini provider ready with model {model_name}")
    except Exception as exc:
        db.rollback()
        logger.error(f"[sensei] could not configure the Gemini provider: {exc}")
    finally:
        db.close()
