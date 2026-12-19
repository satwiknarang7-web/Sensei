"""A student's own data: download all of it, or delete the account and everything in it."""

from typing import Optional

from app.db.engine import SessionLocal
from app.sensei import accounts, jobs, models
from app.sensei.accounts import (SenseiPasswordReset, SenseiSession, SenseiTaskOwner, SenseiUser,
                                 SenseiUserStatus)
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Everything a student owns, by user_id. (Uploaded PDFs live on the source row until they are read.)
OWNED = [models.Notebook, models.Source, models.Figure, models.Output, models.ChatMessage, models.UserNote,
         models.StudyProgress, models.Job, models.UsageEvent]


def _iso(dt) -> Optional[str]:
    from app.sensei.notebooks import _iso as iso
    return iso(dt)


def export(user_id: str) -> Optional[dict]:
    """Everything Sensei keeps about one student, as plain JSON (no password hash, no Gemini key)."""
    db = SessionLocal()
    try:
        user = db.get(SenseiUser, user_id)
        if user is None:
            return None
        by_notebook = {}
        for nb in db.query(models.Notebook).filter_by(user_id=user_id).order_by(models.Notebook.created_at).all():
            by_notebook[nb.id] = {"id": nb.id, "title": nb.title, "emoji": nb.emoji, "created_at": _iso(nb.created_at),
                                  "updated_at": _iso(nb.updated_at), "sources": [], "study_tools": [],
                                  "chat": [], "my_notes": []}
        figures = {}
        for f in db.query(models.Figure).filter_by(user_id=user_id).order_by(models.Figure.t).all():
            figures.setdefault(f.source_id, []).append(
                {"at_seconds": f.t, "caption": f.caption, "about": models.loads(f.info, {})})
        for s in db.query(models.Source).filter_by(user_id=user_id).order_by(models.Source.created_at).all():
            if s.notebook_id in by_notebook:
                by_notebook[s.notebook_id]["sources"].append({
                    "id": s.id, "kind": s.kind, "title": s.title, "url": s.url, "status": s.status,
                    "duration_seconds": s.duration_seconds, "pages": s.pages, "ticked": s.selected,
                    "details": models.loads(s.meta, {}), "content": models.loads(s.content, s.content),
                    "diagrams": figures.get(s.id, []), "added_at": _iso(s.created_at)})
        progress = {p.output_id: models.loads(p.data, {})
                    for p in db.query(models.StudyProgress).filter_by(user_id=user_id).all()}
        for o in db.query(models.Output).filter_by(user_id=user_id).order_by(models.Output.created_at).all():
            if o.notebook_id in by_notebook:
                content = o.content if o.kind == "notes" else models.loads(o.content, o.content)
                by_notebook[o.notebook_id]["study_tools"].append({
                    "id": o.id, "kind": o.kind, "title": o.title, "status": o.status, "content": content,
                    "my_progress": progress.get(o.id), "made_at": _iso(o.created_at)})
        for m in db.query(models.ChatMessage).filter_by(user_id=user_id).order_by(models.ChatMessage.created_at).all():
            if m.notebook_id in by_notebook:
                by_notebook[m.notebook_id]["chat"].append({"from": "you" if m.role == "user" else "Sensei",
                                                           "text": m.content, "at": _iso(m.created_at)})
        for n in db.query(models.UserNote).filter_by(user_id=user_id).order_by(models.UserNote.created_at).all():
            if n.notebook_id in by_notebook:
                by_notebook[n.notebook_id]["my_notes"].append({"title": n.title, "body": n.body,
                                                               "updated_at": _iso(n.updated_at)})
        usage = [{"day": u.day, "what": u.kind, "count": u.units}
                 for u in db.query(models.UsageEvent).filter_by(user_id=user_id).order_by(models.UsageEvent.created_at).all()]
        return {
            "about": "Everything Sensei stores about you. Your password and Gemini key are not included.",
            "exported_at": _iso(models.now()),
            "account": {"email": user.email, "name": user.name, "created_at": _iso(user.created_at),
                        "has_gemini_key": bool(user.gemini_key_enc)},
            "notebooks": list(by_notebook.values()),
            "usage": usage,
        }
    finally:
        db.close()


def delete_everything(user_id: str) -> bool:
    """Delete an account and all it owns. Work in progress is cancelled first."""
    db = SessionLocal()
    try:
        if db.get(SenseiUser, user_id) is None:
            return False
        targets = [j.target_id for j in db.query(models.Job).filter(
            models.Job.user_id == user_id, models.Job.status.in_(("queued", "running"))).all()]
    finally:
        db.close()
    for target in targets:
        jobs.cancel(target, user_id)

    db = SessionLocal()
    try:
        for table in OWNED:
            db.query(table).filter(table.user_id == user_id).delete(synchronize_session=False)
        for table in (SenseiSession, SenseiPasswordReset, SenseiTaskOwner):
            db.query(table).filter(table.user_id == user_id).delete(synchronize_session=False)
        db.query(SenseiUserStatus).filter_by(user_id=user_id).delete(synchronize_session=False)
        db.query(SenseiUser).filter_by(id=user_id).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    logger.info(f"[privacy] deleted account {user_id} and all its data")
    return True


def delete_own_account(user: accounts.User, password: str) -> None:
    """A student deleting themselves must type their password (raises AccountError)."""
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user.id)
        if row is None or not accounts.verify_password(password or "", row.password_hash):
            raise accounts.AccountError("That password isn't right.")
    finally:
        db.close()
    if user.is_admin:
        raise accounts.AccountError("An owner account can't be deleted here. Remove it from SENSEI_ADMIN_EMAILS first.")
    delete_everything(user.id)
