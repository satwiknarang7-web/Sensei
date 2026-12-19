"""Sensei endpoints: status, sign-up/login, and the user's own Gemini key."""

from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.sensei import accounts, settings, usage
from app.utils.response import ResponseWrapper as R

router = APIRouter()


class SignUpBody(BaseModel):
    email: str
    password: str
    name: Optional[str] = ""
    invite_code: Optional[str] = ""


class LoginBody(BaseModel):
    email: str
    password: str


class KeyBody(BaseModel):
    api_key: str


class PasswordBody(BaseModel):
    current_password: str
    new_password: str


def _user(request: Request) -> accounts.User:
    return request.state.sensei_user


def _me(user: accounts.User) -> dict:
    data = user.public()
    data["can_generate"] = bool(accounts.gemini_key_for(user))
    data["video_seconds_used_today"] = usage.used_today(user.id)
    data["daily_video_limit_seconds"] = settings.daily_video_limit_seconds()
    return data


@router.get("/sensei/status")
def sensei_status():
    return R.success({
        "accounts": True,
        "signup_needs_invite": bool(settings.signup_code()),
        "shared_key": settings.shared_key_enabled() and bool(settings.server_gemini_key()),
    })


@router.post("/auth/signup")
async def sign_up(body: SignUpBody):
    try:
        user, token = await run_in_threadpool(accounts.sign_up, body.email, body.password, body.name or "",
                                              body.invite_code or "")
    except accounts.AccountError as exc:
        return R.error(msg=str(exc), code=400)
    return R.success({"token": token, "user": await run_in_threadpool(_me, user)})


@router.post("/auth/login")
async def log_in(body: LoginBody, request: Request):
    client = request.headers.get("x-forwarded-for", "") or (request.client.host if request.client else "")
    try:
        user, token = await run_in_threadpool(accounts.log_in, body.email, body.password, client.split(",")[0])
    except accounts.AccountError as exc:
        return R.error(msg=str(exc), code=400)
    return R.success({"token": token, "user": await run_in_threadpool(_me, user)})


@router.post("/auth/logout")
async def log_out(request: Request):
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        await run_in_threadpool(accounts.log_out, auth[7:].strip())
    return R.success()


@router.get("/auth/me")
async def me(request: Request):
    return R.success(await run_in_threadpool(_me, _user(request)))


@router.post("/auth/password")
async def change_password(body: PasswordBody, request: Request):
    try:
        await run_in_threadpool(accounts.change_password, _user(request).id, body.current_password, body.new_password)
    except accounts.AccountError as exc:
        return R.error(msg=str(exc), code=400)
    return R.success(msg="Password changed")


@router.put("/account/gemini_key")
async def set_gemini_key(body: KeyBody, request: Request):
    from app.sensei.gemini import validate_key

    key = (body.api_key or "").strip()
    if not key:
        return R.error(msg="Paste your Gemini API key.", code=400)
    problem = await run_in_threadpool(validate_key, key)
    if problem:
        return R.error(msg=problem, code=400)
    await run_in_threadpool(accounts.set_gemini_key, _user(request).id, key)
    user = await run_in_threadpool(accounts.user_for_token, (request.headers.get("authorization") or "")[7:].strip())
    return R.success(await run_in_threadpool(_me, user or _user(request)), msg="Gemini key saved")


@router.delete("/account/gemini_key")
async def delete_gemini_key(request: Request):
    await run_in_threadpool(accounts.set_gemini_key, _user(request).id, None)
    return R.success(msg="Gemini key removed")


@router.get("/my_tasks")
async def my_tasks(request: Request):
    return R.success(await run_in_threadpool(accounts.tasks_of, _user(request).id))
