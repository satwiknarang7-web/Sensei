"""Thin wrapper around the official google-genai SDK.

Handles: picking a model, JSON (structured) output, and waiting/retrying when the
free tier returns 429 (rate limit) or 5xx.
"""

import re
import threading
import time
from typing import Any, List, Optional, Type, TypeVar

from pydantic import BaseModel

from app.sensei import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

_clients: dict = {}  # api key -> genai.Client (each user has their own key)
_model_name: Optional[str] = None
_lock = threading.Lock()

# Used only when the model list can't be read.
FALLBACK_MODEL = "gemini-2.5-flash"


class GeminiUnavailable(RuntimeError):
    pass


def get_client(api_key: Optional[str] = None):
    key = (api_key or settings.gemini_api_key()).strip()
    if not key:
        raise GeminiUnavailable("No Gemini API key: add yours in Sensei's settings")
    client = _clients.get(key)
    if client is None:
        from google import genai

        client = genai.Client(api_key=key)
        _clients[key] = client
    return client


def validate_key(api_key: str) -> str:
    """Check a key by listing models. Returns an error message, or "" if the key works."""
    from google import genai

    try:
        client = genai.Client(api_key=api_key.strip())  # keep a reference while listing
        next(iter(client.models.list()), None)
        return ""
    except Exception as exc:
        msg = str(exc)
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            return "Google says this API key is not valid."
        return f"Could not check the key with Google: {msg[:200]}"


def _score(name: str) -> tuple:
    """Rank Flash models: prefer non-lite, non-preview, highest version."""
    n = name.lower()
    m = re.search(r"(\d+)(?:\.(\d+))?", n)
    version = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    return (
        "lite" not in n,
        "preview" not in n and "exp" not in n,
        version,
    )


def resolve_model() -> str:
    """Return the configured model, or the best available Flash model."""
    global _model_name
    with _lock:
        if _model_name:
            return _model_name
        configured = settings.gemini_model()
        if configured:
            _model_name = configured
            return _model_name
        try:
            names: List[str] = []
            for m in get_client().models.list():
                name = (getattr(m, "name", "") or "").replace("models/", "")
                actions = getattr(m, "supported_actions", None) or []
                if actions and "generateContent" not in actions:
                    continue
                low = name.lower()
                if "flash" not in low:
                    continue
                if any(bad in low for bad in ("image", "tts", "live", "audio", "embedding", "thinking", "8b")):
                    continue
                names.append(name)
            if names:
                names.sort(key=_score, reverse=True)
                _model_name = names[0]
            else:
                _model_name = FALLBACK_MODEL
        except Exception as exc:
            logger.warning(f"[sensei] could not list Gemini models ({exc}); using {FALLBACK_MODEL}")
            _model_name = FALLBACK_MODEL
        logger.info(f"[sensei] using Gemini model: {_model_name}")
        return _model_name


def _retry_delay(exc: Exception, attempt: int) -> Optional[float]:
    """Seconds to wait before retrying, or None if the error is not retryable."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    raw = str(exc)
    if code is None:
        m = re.search(r"\b(429|500|502|503|504)\b", raw)
        code = int(m.group(1)) if m else None
    if code not in (429, 500, 502, 503, 504):
        return None
    m = re.search(r"retry(?:Delay|_delay)?['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", raw, re.IGNORECASE)
    if m:
        return min(float(m.group(1)) + 1, 120.0)
    return min(5.0 * (2 ** attempt), 90.0)


def generate_json(parts: List[Any], schema: Type[T], *, low_media_resolution: bool = False,
                  max_output_tokens: int = 32768, attempts: int = 6) -> T:
    """Call Gemini and parse the response into ``schema``."""
    from google.genai import types

    client = get_client()
    config_kwargs = dict(
        response_mime_type="application/json",
        response_schema=schema,
        max_output_tokens=max_output_tokens,
        temperature=0.3,
    )
    if low_media_resolution:
        config_kwargs["media_resolution"] = types.MediaResolution.MEDIA_RESOLUTION_LOW
    config = types.GenerateContentConfig(**config_kwargs)

    last_exc: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            resp = client.models.generate_content(
                model=resolve_model(),
                contents=types.Content(role="user", parts=parts),
                config=config,
            )
            parsed = getattr(resp, "parsed", None)
            if isinstance(parsed, schema):
                return parsed
            text = getattr(resp, "text", None) or ""
            if not text.strip():
                raise ValueError("Gemini returned an empty response")
            return schema.model_validate_json(text)
        except Exception as exc:
            last_exc = exc
            delay = _retry_delay(exc, attempt)
            if delay is None or attempt == attempts - 1:
                raise
            logger.warning(f"[sensei] Gemini busy/limited ({exc}); retrying in {delay:.0f}s")
            time.sleep(delay)
    raise last_exc or RuntimeError("Gemini call failed")
