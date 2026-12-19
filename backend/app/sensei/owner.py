"""The owner dashboard (only SENSEI_ADMIN_EMAILS reach /api/owner/...), and a student's privacy routes."""

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from starlette.concurrency import run_in_threadpool

from app.db.engine import SessionLocal, get_engine
from app.sensei import accounts, limits, models, privacy, security, settings
from app.sensei.accounts import SenseiUser, SenseiUserStatus
from app.sensei.http import fail, ok
from app.sensei.notebooks import _iso

router = APIRouter()

NEON_FREE_BYTES = 512 * 1024 * 1024  # Neon's free plan: 0.5 GB per project
PAGE = 50


def _user(request: Request) -> accounts.User:
    return request.state.sensei_user


def _count(db, table, **filters) -> int:
    return db.query(func.count()).select_from(table).filter_by(**filters).scalar() or 0


def _database_bytes(db) -> Optional[int]:
    """How big the database is: Postgres reports it; for SQLite, the file size."""
    engine = get_engine()
    try:
        if engine.dialect.name == "postgresql":
            return int(db.execute(text("SELECT pg_database_size(current_database())")).scalar())
        if engine.dialect.name == "sqlite" and engine.url.database and engine.url.database != ":memory:":
            return os.path.getsize(engine.url.database)
    except Exception:
        return None
    return None


def overview() -> dict:
    db = SessionLocal()
    try:
        day = limits.today()
        since = datetime.now(timezone.utc) - timedelta(days=1)

        def used(kind, user_id=None):
            q = db.query(func.coalesce(func.sum(models.UsageEvent.units), 0)).filter(
                models.UsageEvent.kind == kind, models.UsageEvent.day == day)
            if user_id:
                q = q.filter(models.UsageEvent.user_id == user_id)
            else:
                q = q.filter(models.UsageEvent.user_id != "*shared*")
            return int(q.scalar() or 0)

        queue = {}
        for lane, status, n in (db.query(models.Job.lane, models.Job.status, func.count())
                                .filter(models.Job.status.in_(("queued", "running")))
                                .group_by(models.Job.lane, models.Job.status).all()):
            queue.setdefault(lane, {"queued": 0, "running": 0})[status] = n
        failed_today = (db.query(func.count()).select_from(models.Job)
                        .filter(models.Job.status == "failed", models.Job.finished_at >= since).scalar() or 0)
        content = (db.query(func.coalesce(func.sum(models.Source.size_bytes), 0)).scalar() or 0) + \
                  (db.query(func.coalesce(func.sum(func.length(models.Figure.data)), 0)).scalar() or 0)
        database = _database_bytes(db)
        is_postgres = get_engine().dialect.name == "postgresql"
        return {
            "people": {
                "accounts": _count(db, SenseiUser),
                "max_accounts": limits.get("max_accounts"),
                "active_today": db.query(func.count()).select_from(SenseiUserStatus)
                                  .filter(SenseiUserStatus.last_seen_at >= since).scalar() or 0,
                "paused": db.query(func.count()).select_from(SenseiUserStatus)
                            .filter(SenseiUserStatus.disabled_at.isnot(None)).scalar() or 0,
            },
            "content": {
                "notebooks": _count(db, models.Notebook), "sources": _count(db, models.Source),
                "study_tools": _count(db, models.Output), "chat_messages": _count(db, models.ChatMessage),
                "my_notes": _count(db, models.UserNote),
            },
            "today": {
                "generations": used("generation"), "chat": used("chat"),
                "shared_key_generations": used("generation", "*shared*"),
                "shared_key_limit": limits.get("shared_key_daily_generations"),
                "failed_jobs_24h": failed_today,
            },
            "queue": queue,
            "storage": {
                "content_bytes": int(content), "database_bytes": database,
                "database_limit_bytes": NEON_FREE_BYTES if is_postgres else None,
                "database_kind": "Neon Postgres" if is_postgres else get_engine().dialect.name,
            },
            "setup": {
                "signup_mode": limits.signup_mode(),
                "invite_code_set": bool(settings.signup_code()),
                "server_key_set": bool(settings.server_gemini_key()),
                "proxy_secret_set": bool(security.proxy_secret()),
                "owner_emails": len(settings.admin_emails()),
                "password_reset_email": _mail_ready(),
            },
        }
    finally:
        db.close()


def _mail_ready() -> bool:
    try:
        from app.sensei import mailer
        return bool(mailer.configured())
    except Exception:
        return False


def list_users(query: str, page: int) -> dict:
    db = SessionLocal()
    try:
        q = db.query(SenseiUser)
        if query:
            q = q.filter(func.lower(SenseiUser.email).contains(query.strip().lower()))
        total = q.count()
        rows = q.order_by(SenseiUser.created_at.desc()).offset(page * PAGE).limit(PAGE).all()
        ids = [r.id for r in rows]
        status = {s.user_id: s for s in db.query(SenseiUserStatus).filter(SenseiUserStatus.user_id.in_(ids)).all()}
        notebooks = dict(db.query(models.Notebook.user_id, func.count()).filter(models.Notebook.user_id.in_(ids))
                         .group_by(models.Notebook.user_id).all())
        sizes = dict(db.query(models.Source.user_id, func.coalesce(func.sum(models.Source.size_bytes), 0))
                     .filter(models.Source.user_id.in_(ids)).group_by(models.Source.user_id).all())
        figure_sizes = dict(db.query(models.Figure.user_id, func.coalesce(func.sum(func.length(models.Figure.data)), 0))
                            .filter(models.Figure.user_id.in_(ids)).group_by(models.Figure.user_id).all())
        today = {}
        for user_id, kind, units in (db.query(models.UsageEvent.user_id, models.UsageEvent.kind,
                                              func.sum(models.UsageEvent.units))
                                     .filter(models.UsageEvent.user_id.in_(ids), models.UsageEvent.day == limits.today())
                                     .group_by(models.UsageEvent.user_id, models.UsageEvent.kind).all()):
            today.setdefault(user_id, {})[kind] = int(units or 0)
        owners = settings.admin_emails()
        users = []
        for r in rows:
            st = status.get(r.id)
            users.append({
                "id": r.id, "email": r.email, "name": r.name, "created_at": _iso(r.created_at),
                "last_seen_at": _iso(st.last_seen_at) if st else None,
                "paused": bool(st and st.disabled_at), "is_owner": r.email.lower() in owners,
                "has_gemini_key": bool(r.gemini_key_enc), "notebooks": int(notebooks.get(r.id, 0)),
                "storage_bytes": int(sizes.get(r.id, 0) or 0) + int(figure_sizes.get(r.id, 0) or 0),
                "generations_today": today.get(r.id, {}).get("generation", 0),
                "chat_today": today.get(r.id, {}).get("chat", 0),
            })
        return {"users": users, "total": total, "page": page, "page_size": PAGE}
    finally:
        db.close()


def _target(user_id: str, me: accounts.User):
    target = accounts.get_user(user_id)
    if target is None:
        return None, fail("That account no longer exists.", 404)
    if target.id == me.id:
        return None, fail("Use your own Account page for your account.", 400)
    if target.is_admin:
        return None, fail("Owner accounts can't be changed here.", 400)
    return target, None


@router.get("/owner/overview")
async def owner_overview():
    return ok(await run_in_threadpool(overview))


@router.get("/owner/users")
async def owner_users(q: str = "", page: int = 0):
    return ok(await run_in_threadpool(list_users, q[:200], max(0, min(page, 10000))))


class PauseBody(BaseModel):
    paused: bool


@router.post("/owner/users/{user_id}/pause")
async def owner_pause(user_id: str, body: PauseBody, request: Request):
    target, problem = _target(user_id, _user(request))
    if problem:
        return problem
    try:
        await run_in_threadpool(accounts.set_disabled, target.id, body.paused)
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    return ok({"paused": body.paused}, msg=f"{target.email} is {'paused' if body.paused else 'active again'}")


@router.delete("/owner/users/{user_id}")
async def owner_delete(user_id: str, request: Request):
    target, problem = _target(user_id, _user(request))
    if problem:
        return problem
    await run_in_threadpool(privacy.delete_everything, target.id)
    return ok(msg=f"Deleted {target.email} and all their notebooks")


# ---------- a student's own data ----------

@router.get("/account/export")
async def export_my_data(request: Request):
    data = await run_in_threadpool(privacy.export, _user(request).id)
    if data is None:
        return fail("Account not found", 404)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="sensei-my-data-{day}.json"',
                 "Cache-Control": "no-store"},
    )


class DeleteBody(BaseModel):
    password: str = Field(..., max_length=256)


@router.post("/account/delete")
async def delete_my_account(body: DeleteBody, request: Request):
    try:
        await run_in_threadpool(privacy.delete_own_account, _user(request), body.password)
    except accounts.AccountError as exc:
        return fail(str(exc), 400)
    response = ok(msg="Your account and everything in it has been deleted.")
    security.clear_session_cookie(response, request)
    return response
