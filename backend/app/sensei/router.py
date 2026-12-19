"""Sensei endpoints: status, sign-up/login, and the user's own Gemini key."""

from typing import Optional

import html
import re

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.sensei import accounts, limits, mailer, security, settings
from app.sensei.http import fail, ok
from app.utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)


class SignUpBody(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., max_length=256)
    name: Optional[str] = Field("", max_length=120)
    invite_code: Optional[str] = Field("", max_length=100)


class LoginBody(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., max_length=256)


class KeyBody(BaseModel):
    api_key: str = Field(..., max_length=300)


class PasswordBody(BaseModel):
    current_password: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=256)


class ForgotBody(BaseModel):
    email: str = Field(..., max_length=320)


class ResetBody(BaseModel):
    token: str = Field(..., max_length=200)
    password: str = Field(..., max_length=256)


class ResetLinkBody(BaseModel):
    email: str = Field(..., max_length=320)


def _client(request: Request) -> str:
    return security.client_ip(request)


def _site_url(request: Request) -> str:
    """Where reset links point. SENSEI_APP_URL in production; a localhost Origin is trusted for
    local development only (any other Origin could be forged to steal the token)."""
    url = settings.app_url()
    if url:
        return url
    origin = (request.headers.get("origin") or "").rstrip("/")
    if re.match(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$", origin):
        return origin
    return ""


def _user(request: Request) -> accounts.User:
    return request.state.sensei_user


def _me(user: accounts.User) -> dict:
    data = user.public()
    data["can_generate"] = bool(accounts.gemini_key_for(user))
    data["uses_shared_key"] = accounts.uses_shared_key(user) and data["can_generate"]
    data["usage"] = limits.usage_summary(user)
    return data


def _signed_in(request: Request, user: accounts.User, token: str, msg: str = "ok"):
    response = ok({"user": _me(user)}, msg)
    security.set_session_cookie(response, request, token, accounts.SESSION_DAYS)
    return response


@router.get("/sys_health")
def health():
    return ok({"status": "ok"})


@router.get("/sensei/status")
def sensei_status():
    mode = limits.signup_mode()
    return ok({
        "signup_mode": mode,
        "signup_needs_invite": mode == "invite" or bool(settings.signup_code()),
        "password_reset_email": mailer.configured() and bool(settings.app_url()),
    })


@router.post("/auth/signup")
async def sign_up(body: SignUpBody, request: Request):
    try:
        user, token = await run_in_threadpool(accounts.sign_up, body.email, body.password, body.name or "",
                                              body.invite_code or "")
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    return await run_in_threadpool(_signed_in, request, user, token)


@router.post("/auth/login")
async def log_in(body: LoginBody, request: Request):
    try:
        user, token = await run_in_threadpool(accounts.log_in, body.email, body.password, _client(request))
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    return await run_in_threadpool(_signed_in, request, user, token)


def _send_reset_email(user: accounts.User, link: str) -> None:
    name = html.escape(user.name or "there")
    safe_link = html.escape(link, quote=True)
    text = (f"Hi {user.name or 'there'},\n\nSomeone (hopefully you) asked to reset your Sensei password.\n"
            f"Open this link within {accounts.RESET_MINUTES} minutes to choose a new one:\n\n{link}\n\n"
            "If you didn't ask for this, ignore this email; your password stays the same.")
    page = f"""<div style="font-family:Georgia,serif;background:#f7f1e5;padding:32px">
<div style="max-width:480px;margin:auto;background:#fffaf1;border:1px solid #e6dccb;border-radius:16px;padding:32px;color:#1f1b16">
<p style="font-size:22px;margin:0 0 16px">Sensei</p>
<p style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6">Hi {name},<br><br>
Someone (hopefully you) asked to reset your Sensei password. This link works for {accounts.RESET_MINUTES} minutes.</p>
<p style="margin:28px 0"><a href="{safe_link}" style="background:#c44230;color:#fffaf1;padding:12px 22px;border-radius:999px;text-decoration:none;font-family:Arial,sans-serif;font-size:15px">Choose a new password</a></p>
<p style="font-family:Arial,sans-serif;font-size:13px;color:#6b6155">If you didn't ask for this, ignore this email; your password stays the same.</p>
</div></div>"""
    try:
        mailer.send(user.email, "Reset your Sensei password", text, page)
    except Exception as exc:  # never reveal to the requester whether the account exists
        logger.error(f"Password reset email failed: {exc}")


@router.post("/auth/forgot_password")
async def forgot_password(body: ForgotBody, request: Request, background: BackgroundTasks):
    site = _site_url(request)
    if not mailer.configured() or not site:
        return fail("Password reset by email isn't set up on this Sensei yet. "
                    "Ask the site owner to send you a reset link.", 400)
    try:
        found = await run_in_threadpool(accounts.create_reset_token, body.email, _client(request))
    except accounts.AccountError as exc:
        return fail(str(exc), 429)
    if found:
        user, token = found
        background.add_task(_send_reset_email, user, f"{site}/reset-password?token={token}")
    # Same answer either way, so this can't be used to find out who has an account.
    return ok(msg="If an account uses that email, a reset link is on its way.")


@router.post("/auth/reset_password")
async def reset_password(body: ResetBody, request: Request):
    try:
        user, token = await run_in_threadpool(accounts.reset_password, body.token, body.password)
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    return await run_in_threadpool(_signed_in, request, user, token, "Password changed")


@router.post("/auth/logout")
async def log_out(request: Request):
    token = security.session_token(request)
    if token:
        await run_in_threadpool(accounts.log_out, token)
    response = ok()
    security.clear_session_cookie(response, request)
    return response


@router.get("/auth/me")
async def me(request: Request):
    return ok(await run_in_threadpool(_me, _user(request)))


@router.post("/auth/password")
async def change_password(body: PasswordBody, request: Request):
    try:
        await run_in_threadpool(accounts.change_password, _user(request).id, body.current_password, body.new_password)
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    return ok(msg="Password changed")


@router.put("/account/gemini_key")
async def set_gemini_key(body: KeyBody, request: Request):
    from app.sensei.gemini import validate_key

    key = (body.api_key or "").strip()
    if not key:
        return fail("Paste your Gemini API key.", 400)
    if len(key) > 200:
        return fail("That doesn't look like a Gemini API key.", 400)
    problem = await run_in_threadpool(validate_key, key)
    if problem:
        return fail(problem, 400)
    user = _user(request)
    await run_in_threadpool(accounts.set_gemini_key, user.id, key)
    user.has_gemini_key = True
    return ok(await run_in_threadpool(_me, user), msg="Gemini key saved")


@router.delete("/account/gemini_key")
async def delete_gemini_key(request: Request):
    user = _user(request)
    await run_in_threadpool(accounts.set_gemini_key, user.id, None)
    user.has_gemini_key = False
    return ok(await run_in_threadpool(_me, user), msg="Gemini key removed")


# ---------- owner ----------

class LimitsBody(BaseModel):
    values: dict = Field(..., max_length=50)


@router.get("/owner/limits")
async def owner_limits():
    return ok({"limits": await run_in_threadpool(limits.all_limits), "signup_mode": limits.signup_mode()})


@router.put("/owner/limits")
async def owner_save_limits(body: LimitsBody):
    try:
        await run_in_threadpool(limits.save, body.values)
    except ValueError as exc:
        return fail(str(exc), 400)
    return ok({"limits": await run_in_threadpool(limits.all_limits), "signup_mode": limits.signup_mode()},
              msg="Limits saved")


@router.post("/owner/reset_link")
async def owner_reset_link(body: ResetLinkBody, request: Request):
    """A reset link for a student who is locked out (useful without email set up)."""
    site = _site_url(request) or (request.headers.get("origin") or "").rstrip("/")
    try:
        found = await run_in_threadpool(accounts.create_reset_token, body.email, _client(request), 24 * 60)
    except accounts.AccountError as exc:
        return fail(str(exc), 429)
    if not found:
        return fail("No account uses that email.", 404)
    return ok({"link": f"{site}/reset-password?token={found[1]}", "expires_in_hours": 24})
