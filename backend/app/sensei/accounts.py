"""User accounts: sign-up, login sessions, and each user's own Gemini key.

- Passwords are hashed with scrypt (Python standard library).
- Session tokens are random; only their SHA-256 is stored.
- Gemini keys are encrypted (Fernet) with a server secret: SENSEI_SECRET_KEY if set,
  otherwise one generated on first start and kept in the database.
"""

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Boolean, Column, DateTime, String, Text

from app.db.engine import Base, SessionLocal, get_engine
from app.sensei import settings

SESSION_DAYS = 30
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SenseiUser(Base):
    __tablename__ = "sensei_users"
    id = Column(String(36), primary_key=True)
    email = Column(String(320), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=True)
    password_hash = Column(String(255), nullable=False)
    gemini_key_enc = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)


class SenseiSession(Base):
    __tablename__ = "sensei_sessions"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(String(36), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class SenseiPasswordReset(Base):
    __tablename__ = "sensei_password_resets"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(String(36), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class SenseiTaskOwner(Base):
    __tablename__ = "sensei_task_owners"
    task_id = Column(String(64), primary_key=True)
    user_id = Column(String(36), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)


class SenseiUserStatus(Base):
    """Owner-set pause, and when the student was last active (a separate table, so no column migration)."""
    __tablename__ = "sensei_user_status"
    user_id = Column(String(36), primary_key=True)
    disabled_at = Column(DateTime(timezone=True), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)


class SenseiMeta(Base):
    __tablename__ = "sensei_meta"
    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False)


@dataclass
class User:
    id: str
    email: str
    name: str
    has_gemini_key: bool
    is_admin: bool

    def public(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "has_gemini_key": self.has_gemini_key,
            "is_admin": self.is_admin,
        }


class AccountError(ValueError):
    pass


def init() -> None:
    tables = [m.__table__ for m in (SenseiUser, SenseiSession, SenseiPasswordReset, SenseiTaskOwner, SenseiMeta,
                                    SenseiUserStatus)]
    Base.metadata.create_all(bind=get_engine(), tables=tables)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------- passwords ----------

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64),
                                n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except Exception:
        return False


# ---------- key encryption ----------

_fernet: Optional[Fernet] = None
_fernet_lock = threading.Lock()


def _get_fernet() -> Fernet:
    global _fernet
    with _fernet_lock:
        if _fernet:
            return _fernet
        secret = (os.getenv("SENSEI_SECRET_KEY") or "").strip()
        if not secret:
            db = SessionLocal()
            try:
                row = db.get(SenseiMeta, "secret_key")
                if row is None:
                    row = SenseiMeta(key="secret_key", value=secrets.token_urlsafe(48))
                    db.add(row)
                    db.commit()
                secret = row.value
            finally:
                db.close()
        key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
        _fernet = Fernet(key)
        return _fernet


def _encrypt(text: str) -> str:
    return _get_fernet().encrypt(text.encode()).decode()


def _decrypt(token: str) -> Optional[str]:
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


# ---------- login throttling ----------

_failures: dict = {}
_fail_lock = threading.Lock()
MAX_FAILURES = 8
FAIL_WINDOW = 15 * 60


def _throttle_check(key: str) -> None:
    with _fail_lock:
        recent = [t for t in _failures.get(key, []) if time.time() - t < FAIL_WINDOW]
        _failures[key] = recent
        if len(recent) >= MAX_FAILURES:
            raise AccountError("Too many attempts. Please wait 15 minutes and try again.")


def _throttle_fail(key: str) -> None:
    with _fail_lock:
        _failures.setdefault(key, []).append(time.time())


# ---------- users & sessions ----------

def _to_user(row: SenseiUser) -> User:
    return User(
        id=row.id,
        email=row.email,
        name=row.name or row.email.split("@")[0],
        has_gemini_key=bool(row.gemini_key_enc),
        is_admin=row.email.lower() in settings.admin_emails(),
    )


def _new_session(db, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    db.add(SenseiSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
                         expires_at=_now() + timedelta(days=SESSION_DAYS)))
    db.commit()
    return token


def sign_up(email: str, password: str, name: str = "", invite_code: str = "") -> tuple[User, str]:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise AccountError("Please enter a valid email address.")
    if len(password or "") < 8:
        raise AccountError("Use a password with at least 8 characters.")
    from app.sensei import limits

    is_owner = email in settings.admin_emails()  # the owner can always sign up
    mode = limits.signup_mode()
    if not is_owner:
        if mode == "closed":
            raise AccountError("Sign-up is closed on this Sensei right now.")
        code = settings.signup_code()
        if (mode == "invite" or code) and not (
                code and hmac.compare_digest((invite_code or "").strip().encode(), code.encode())):
            raise AccountError("That invite code isn't right. Ask the owner of this Sensei for one.")
    db = SessionLocal()
    try:
        if db.query(SenseiUser).filter_by(email=email).first():
            raise AccountError("An account with this email already exists. Try logging in.")
        if not is_owner and db.query(SenseiUser).count() >= limits.get("max_accounts"):
            raise AccountError("Sensei is full right now. Please try again later.")
        row = SenseiUser(id=str(uuid.uuid4()), email=email, name=(name or "").strip()[:120] or None,
                         password_hash=hash_password(password), created_at=_now())
        db.add(row)
        db.commit()
        return _to_user(row), _new_session(db, row.id)
    finally:
        db.close()


def log_in(email: str, password: str, client: str = "") -> tuple[User, str]:
    email = (email or "").strip().lower()
    throttle_key = f"{email}|{client}"
    _throttle_check(throttle_key)
    db = SessionLocal()
    try:
        row = db.query(SenseiUser).filter_by(email=email).first()
        if not row or not verify_password(password or "", row.password_hash):
            _throttle_fail(throttle_key)
            raise AccountError("Wrong email or password.")
        status = db.get(SenseiUserStatus, row.id)
        if status and status.disabled_at:
            raise AccountError("This account has been paused. Contact the owner of this Sensei.")
        _mark_seen(db, row.id, status)
        return _to_user(row), _new_session(db, row.id)
    finally:
        db.close()


def log_out(token: str) -> None:
    db = SessionLocal()
    try:
        db.query(SenseiSession).filter_by(token_hash=hashlib.sha256(token.encode()).hexdigest()).delete()
        db.commit()
    finally:
        db.close()


def user_for_token(token: str) -> Optional[User]:
    if not token:
        return None
    db = SessionLocal()
    try:
        sess = db.get(SenseiSession, hashlib.sha256(token.encode()).hexdigest())
        if not sess or _aware(sess.expires_at) < _now():
            return None
        row = db.get(SenseiUser, sess.user_id)
        if not row:
            return None
        status = db.get(SenseiUserStatus, row.id)
        if status and status.disabled_at:
            return None
        _mark_seen(db, row.id, status)
        return _to_user(row)
    finally:
        db.close()


SEEN_EVERY = timedelta(minutes=10)


def _mark_seen(db, user_id: str, status: Optional[SenseiUserStatus]) -> None:
    """Remember when a student was last active (written at most every 10 minutes)."""
    if status and status.last_seen_at and _now() - _aware(status.last_seen_at) < SEEN_EVERY:
        return
    if status is None:
        status = SenseiUserStatus(user_id=user_id)
        db.add(status)
    status.last_seen_at = _now()
    try:
        db.commit()
    except Exception:  # two requests at once may both try to add the row; either write is fine
        db.rollback()


def set_disabled(user_id: str, disabled: bool) -> bool:
    """Pause or unpause an account. Pausing also signs it out everywhere."""
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user_id)
        if row is None:
            return False
        if disabled and row.email.lower() in settings.admin_emails():
            raise AccountError("An owner account can't be paused.")
        status = db.get(SenseiUserStatus, user_id) or SenseiUserStatus(user_id=user_id)
        status.disabled_at = _now() if disabled else None
        db.merge(status)
        if disabled:
            db.query(SenseiSession).filter_by(user_id=user_id).delete()
        db.commit()
        return True
    finally:
        db.close()


def get_user(user_id: str) -> Optional[User]:
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user_id)
        return _to_user(row) if row else None
    finally:
        db.close()


def set_gemini_key(user_id: str, api_key: Optional[str]) -> None:
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user_id)
        if not row:
            raise AccountError("Account not found.")
        row.gemini_key_enc = _encrypt(api_key.strip()) if api_key else None
        db.commit()
    finally:
        db.close()


def gemini_key_for(user: User) -> Optional[str]:
    """The key a user's jobs run with: their own, else the server's for admins (or for
    everyone when SENSEI_SHARED_KEY=true)."""
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user.id)
        own = _decrypt(row.gemini_key_enc) if row and row.gemini_key_enc else None
    finally:
        db.close()
    if own:
        return own
    if user.is_admin:
        return settings.server_gemini_key() or None
    if shared_key_available():
        return settings.server_gemini_key() or None
    return None


def shared_key_available() -> bool:
    """The owner allows students without a key to use the server key, and today's shared allowance
    isn't used up."""
    from app.sensei import limits

    cap = limits.get("shared_key_daily_generations")
    if cap <= 0 or not settings.server_gemini_key():
        return False
    return limits.used_today("*shared*", "generation") < cap


def uses_shared_key(user: User) -> bool:
    """True when this user's work would run on the owner's key because they have none of their own."""
    if user.is_admin:
        return False
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user.id)
        return not (row and row.gemini_key_enc)
    finally:
        db.close()


def change_password(user_id: str, current: str, new: str) -> None:
    if len(new or "") < 8:
        raise AccountError("Use a password with at least 8 characters.")
    db = SessionLocal()
    try:
        row = db.get(SenseiUser, user_id)
        if not row or not verify_password(current or "", row.password_hash):
            raise AccountError("Your current password is wrong.")
        row.password_hash = hash_password(new)
        db.commit()
    finally:
        db.close()


# ---------- password reset ----------

RESET_MINUTES = 60
MAX_RESET_REQUESTS = 5


def create_reset_token(email: str, client: str = "", minutes: int = RESET_MINUTES) -> Optional[tuple[User, str]]:
    """A single-use reset token for this email, or None when no such account exists.
    Requests are throttled per email and per client so the endpoint can't be used to spam."""
    email = (email or "").strip().lower()
    for key in (f"reset|{email}", f"reset-client|{client}"):
        with _fail_lock:
            recent = [t for t in _failures.get(key, []) if time.time() - t < FAIL_WINDOW]
            if len(recent) >= MAX_RESET_REQUESTS * (4 if key.startswith("reset-client") else 1):
                raise AccountError("Too many reset requests. Please wait 15 minutes and try again.")
            recent.append(time.time())
            _failures[key] = recent
    db = SessionLocal()
    try:
        row = db.query(SenseiUser).filter_by(email=email).first()
        if not row:
            return None
        db.query(SenseiPasswordReset).filter_by(user_id=row.id).delete()
        token = secrets.token_urlsafe(32)
        db.add(SenseiPasswordReset(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=row.id,
                                   expires_at=_now() + timedelta(minutes=minutes)))
        db.commit()
        return _to_user(row), token
    finally:
        db.close()


def reset_password(token: str, new: str) -> tuple[User, str]:
    """Sets a new password from a reset token, signs out every other device, and returns a
    fresh session."""
    if len(new or "") < 8:
        raise AccountError("Use a password with at least 8 characters.")
    db = SessionLocal()
    try:
        reset = db.get(SenseiPasswordReset, hashlib.sha256((token or "").encode()).hexdigest())
        if not reset or _aware(reset.expires_at) < _now():
            raise AccountError("This reset link has expired or was already used. Ask for a new one.")
        row = db.get(SenseiUser, reset.user_id)
        if not row:
            raise AccountError("Account not found.")
        row.password_hash = hash_password(new)
        db.query(SenseiPasswordReset).filter_by(user_id=row.id).delete()
        db.query(SenseiSession).filter_by(user_id=row.id).delete()
        db.commit()
        with _fail_lock:
            for key in [k for k in _failures if k.startswith(f"{row.email}|")]:
                _failures.pop(key, None)
        return _to_user(row), _new_session(db, row.id)
    finally:
        db.close()


# ---------- task ownership ----------

def record_task(task_id: str, user_id: str) -> None:
    db = SessionLocal()
    try:
        if not db.get(SenseiTaskOwner, task_id):
            db.add(SenseiTaskOwner(task_id=task_id, user_id=user_id, created_at=_now()))
            db.commit()
    finally:
        db.close()


def task_owner(task_id: str) -> Optional[str]:
    db = SessionLocal()
    try:
        row = db.get(SenseiTaskOwner, task_id)
        return row.user_id if row else None
    finally:
        db.close()


def tasks_of(user_id: str) -> list[str]:
    db = SessionLocal()
    try:
        rows = (db.query(SenseiTaskOwner).filter_by(user_id=user_id)
                .order_by(SenseiTaskOwner.created_at.desc()).all())
        return [r.task_id for r in rows]
    finally:
        db.close()
