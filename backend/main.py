"""Sensei API server."""

import os
import sys
from contextlib import asynccontextmanager

# Log lines may contain non-ASCII text; a Windows console (cp1252) would otherwise fail on them.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import StaticFiles

load_dotenv()

from app.sensei import accounts, file_sync, jobs, migrate, models, notes, security, sources, study  # noqa: E402
from app.sensei import notebooks as notebooks_router  # noqa: E402
from app.sensei import chat as chat_router  # noqa: E402
from app.sensei import owner as owner_router  # noqa: E402
from app.sensei import router as sensei_router  # noqa: E402
from app.sensei.http import fail  # noqa: E402
from app.utils.logger import get_logger  # noqa: E402
from ffmpeg_helper import check_ffmpeg  # noqa: E402

logger = get_logger(__name__)

STATIC_DIR = "static"  # v1 diagram images, restored from Neon
os.makedirs(STATIC_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        check_ffmpeg()
        file_sync.restore()  # v1 notes and images saved in Neon (the free host starts with an empty disk)
        accounts.init()
        models.init()
        migrate.run_once()
        sources.register()
        notes.register()
        study.register()
        jobs.start()
        logger.info("[startup] Sensei is ready")
    except Exception:
        logger.exception("[startup FAILED]")
        raise
    yield
    jobs.stop()


app = FastAPI(title="Sensei", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(sensei_router.router, prefix="/api")
app.include_router(notebooks_router.router, prefix="/api")
app.include_router(chat_router.router, prefix="/api")
app.include_router(owner_router.router, prefix="/api")


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return fail("Not found" if exc.status_code == 404 else str(exc.detail), exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "request"
    return fail(f"Please check {field}: {first.get('msg', 'invalid value')}", 422)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    logger.exception(f"Unhandled error on {request.method} {request.url.path}")
    return fail("Something went wrong on our side. Please try again.", 500)


# Order matters: CORS is added last so it wraps everything (errors carry CORS headers).
app.middleware("http")(security.guard)
app.add_middleware(GZipMiddleware, minimum_size=1000)
_origins = [o.strip().rstrip("/") for o in os.getenv("CORS_ALLOW_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", security.CSRF_HEADER],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    port = int(os.getenv("BACKEND_PORT", 8483))
    host = os.getenv("BACKEND_HOST", "0.0.0.0")
    logger.info(f"Starting server on {host}:{port}")
    uvicorn.run(app, host=host, port=port, reload=False, proxy_headers=True)
