"""Startup helpers: access password check and Gemini provider setup from env vars."""

import os

from fastapi import Request
from starlette.responses import JSONResponse

from app.sensei import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

# No sign-in needed. image_proxy is loaded by <img> tags, which can't send headers.
PUBLIC_API_PATHS = {
    "/api/sys_check", "/api/sys_health", "/api/sensei/status", "/api/image_proxy",
    "/api/auth/signup", "/api/auth/login", "/api/auth/forgot_password", "/api/auth/reset_password",
}

# Server-wide settings and the owner's provider keys: admins only (SENSEI_ADMIN_EMAILS).
ADMIN_API_PREFIXES = (
    "/api/add_provider", "/api/get_all_providers", "/api/get_provider_by_id", "/api/update_provider",
    "/api/connect_test", "/api/model_list", "/api/models", "/api/model_enable",
    "/api/get_downloader_cookie", "/api/update_downloader_cookie", "/api/transcriber_config",
    "/api/whisper_models", "/api/proxy_config", "/api/transcriber_models_status",
    "/api/transcriber_download", "/api/deploy_status", "/api/upload",
)


def _bearer(request: Request) -> str:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


async def access_guard(request: Request, call_next):
    """Require a signed-in user on /api (except PUBLIC_API_PATHS), and an admin for settings."""
    path = request.url.path
    request.state.sensei_user = None
    if request.method == "OPTIONS" or not path.startswith("/api") or path in PUBLIC_API_PATHS:
        return await call_next(request)
    from starlette.concurrency import run_in_threadpool

    from app.sensei.accounts import user_for_token

    user = await run_in_threadpool(user_for_token, _bearer(request))
    if user is None:
        return JSONResponse(status_code=401, content={"code": 401, "msg": "Please log in", "data": None})
    if path.startswith(ADMIN_API_PREFIXES) and not user.is_admin:
        return JSONResponse(status_code=403, content={"code": 403, "msg": "Only the owner can change this", "data": None})
    request.state.sensei_user = user
    return await call_next(request)


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "")
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def configure_gemini_provider() -> None:
    """If GEMINI_API_KEY is set, enable BiliNote's built-in Gemini provider and add the model."""
    key = settings.server_gemini_key()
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
