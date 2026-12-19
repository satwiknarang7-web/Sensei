"""Request security: who is calling, from where, how often, and safe response headers.

- Proxy secret: when SENSEI_PROXY_SECRET is set (on Render and Vercel), /api only answers requests that
  came through the Vercel proxy, so the Render address can't be used to get around limits.
- Client IP: taken from the proxy's header only when the secret matches; otherwise the socket address.
- Sessions: an HttpOnly cookie (scripts on the page can't read it).
- CSRF: every request that changes something must carry the X-Sensei header, which other sites can't
  add (browsers block custom headers cross-site unless CORS allows them, and it doesn't).
- Rate limits: per IP and per account, in memory (one server process).
"""

import hmac
import re
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

from fastapi import Request
from starlette.responses import JSONResponse

SESSION_COOKIE = "sensei_session"
CSRF_HEADER = "x-sensei"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# No sign-in needed for these.
PUBLIC_API_PATHS = {
    "/api/sys_health", "/api/sensei/status",
    "/api/auth/signup", "/api/auth/login", "/api/auth/forgot_password", "/api/auth/reset_password",
}
OWNER_API_PREFIXES = ("/api/owner/",)


def proxy_secret() -> str:
    return (os.getenv("SENSEI_PROXY_SECRET") or "").strip()


def came_through_proxy(request: Request) -> bool:
    secret = proxy_secret()
    if not secret:
        return True  # not configured (local development)
    given = request.headers.get("x-sensei-proxy") or ""
    return hmac.compare_digest(given.encode(), secret.encode())


def client_ip(request: Request) -> str:
    if proxy_secret() and came_through_proxy(request):
        forwarded = (request.headers.get("x-sensei-client-ip") or "").strip()
        if forwarded:
            return forwarded[:64]
    return request.client.host if request.client else "unknown"


def session_token(request: Request) -> str:
    return (request.cookies.get(SESSION_COOKIE) or "").strip()


def is_https(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").split(",")[0].strip()
    return proto == "https" or bool(proxy_secret())


def set_session_cookie(response, request: Request, token: str, max_age_days: int) -> None:
    response.set_cookie(
        SESSION_COOKIE, token, max_age=max_age_days * 86400, path="/",
        httponly=True, secure=is_https(request), samesite="lax",
    )


def clear_session_cookie(response, request: Request) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=is_https(request), samesite="lax")


# ---------- rate limits ----------

class RateLimiter:
    """Sliding-window counters: at most `limit` hits per `window` seconds for each key."""

    def __init__(self) -> None:
        self._hits: Dict[str, List[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.time()

    def hit(self, key: str, limit: int, window: float) -> Optional[float]:
        """Record a hit. Returns None if allowed, else the seconds until the next hit is allowed."""
        now = time.time()
        with self._lock:
            if now - self._last_sweep > 300:
                self._sweep(now)
            recent = [t for t in self._hits.get(key, []) if now - t < window]
            if len(recent) >= limit:
                self._hits[key] = recent
                return max(1.0, window - (now - recent[0]))
            recent.append(now)
            self._hits[key] = recent
            return None

    def _sweep(self, now: float) -> None:
        self._last_sweep = now
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] > 3600]:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

# (method, path prefix) -> (bucket, limit, window seconds, keyed by "ip" or "user")
RULES: List[Tuple[str, str, str, int, int, str]] = [
    ("POST", "/api/auth/login", "login", 10, 60, "ip"),
    ("POST", "/api/auth/signup", "signup", 5, 3600, "ip"),
    ("POST", "/api/auth/forgot_password", "forgot", 5, 900, "ip"),
    ("POST", "/api/auth/reset_password", "reset", 10, 900, "ip"),
    ("PUT", "/api/account/gemini_key", "key", 10, 3600, "user"),
    ("GET", "/api/account/export", "export", 5, 3600, "user"),
    ("POST", "/api/account/delete", "delete", 5, 900, "user"),
    ("POST", "/api/notebooks/", "write", 60, 60, "user"),
    ("POST", "re:^/api/notebooks/[^/]+/chat$", "chat", 20, 60, "user"),
]
GLOBAL_IP_LIMIT = (600, 60)  # any /api request, per IP per minute


def rate_limit(request: Request, user_id: Optional[str]) -> Optional[JSONResponse]:
    path, method = request.url.path, request.method.upper()
    ip = client_ip(request)
    wait = limiter.hit(f"all|{ip}", *GLOBAL_IP_LIMIT)
    if wait is None:
        for rule_method, prefix, bucket, limit, window, by in RULES:
            matches = re.match(prefix[3:], path) if prefix.startswith("re:") else path.startswith(prefix)
            if method == rule_method and matches:
                key = f"{bucket}|{user_id if by == 'user' and user_id else ip}"
                wait = limiter.hit(key, limit, window)
                if wait is not None:
                    break
    if wait is None:
        return None
    minutes = int(wait // 60)
    when = f"{minutes} minute{'s' if minutes != 1 else ''}" if minutes else f"{int(wait)} seconds"
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(int(wait))},
        content={"code": 429, "msg": f"Too many requests. Please try again in {when}.", "data": None},
    )


# ---------- headers ----------

API_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def add_headers(request: Request, response) -> None:
    for name, value in API_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.path.startswith("/api"):
        response.headers.setdefault("Cache-Control", "no-store")
        # JSON never needs to run anything; figure images are served with their own type.
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if is_https(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def error(status: int, msg: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": status, "msg": msg, "data": None})


async def guard(request: Request, call_next):
    """Runs on every request: proxy check, CSRF, sign-in, owner check, rate limits, headers."""
    path = request.url.path
    request.state.sensei_user = None
    is_api = path.startswith("/api")

    if is_api and request.method != "OPTIONS":
        if not came_through_proxy(request):
            return error(403, "Please use the Sensei website.")
        if request.method.upper() not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
            return error(403, "This request was blocked for your safety. Reload the page and try again.")

        user = None
        if path not in PUBLIC_API_PATHS:
            from starlette.concurrency import run_in_threadpool

            from app.sensei.accounts import user_for_token

            user = await run_in_threadpool(user_for_token, session_token(request))
            if user is None:
                limited = rate_limit(request, None)
                return limited or error(401, "Please log in")
            if path.startswith(OWNER_API_PREFIXES) and not user.is_admin:
                return error(403, "Only the owner can do this")
            request.state.sensei_user = user

        limited = rate_limit(request, user.id if user else None)
        if limited:
            add_headers(request, limited)
            return limited

    response = await call_next(request)
    add_headers(request, response)
    return response
