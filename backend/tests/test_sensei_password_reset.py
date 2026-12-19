"""Password reset: single-use tokens, expiry, and signing out other devices."""

from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.sensei import accounts


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    tables = [m.__table__ for m in (accounts.SenseiUser, accounts.SenseiSession, accounts.SenseiPasswordReset,
                                     accounts.SenseiTaskOwner, accounts.SenseiMeta)]
    accounts.Base.metadata.create_all(bind=engine, tables=tables)
    monkeypatch.setattr(accounts, "SessionLocal", sessionmaker(bind=engine, autoflush=False))
    accounts._failures.clear()
    yield
    accounts._failures.clear()


def test_reset_sets_new_password_and_signs_out_old_sessions(db):
    _, old_session = accounts.sign_up("ana@example.com", "first-password")
    user, token = accounts.create_reset_token("ANA@example.com ")
    assert user.email == "ana@example.com"

    _, new_session = accounts.reset_password(token, "second-password")

    assert accounts.user_for_token(old_session) is None
    assert accounts.user_for_token(new_session).email == "ana@example.com"
    accounts.log_in("ana@example.com", "second-password")
    with pytest.raises(accounts.AccountError):
        accounts.log_in("ana@example.com", "first-password")


def test_reset_token_works_once(db):
    accounts.sign_up("ben@example.com", "first-password")
    _, token = accounts.create_reset_token("ben@example.com")
    accounts.reset_password(token, "second-password")
    with pytest.raises(accounts.AccountError, match="expired or was already used"):
        accounts.reset_password(token, "third-password")


def test_new_request_replaces_older_link(db):
    accounts.sign_up("cy@example.com", "first-password")
    _, first = accounts.create_reset_token("cy@example.com")
    _, second = accounts.create_reset_token("cy@example.com")
    with pytest.raises(accounts.AccountError):
        accounts.reset_password(first, "second-password")
    accounts.reset_password(second, "second-password")


def test_expired_token_rejected(db, monkeypatch):
    accounts.sign_up("di@example.com", "first-password")
    _, token = accounts.create_reset_token("di@example.com")
    later = accounts._now() + timedelta(minutes=accounts.RESET_MINUTES + 1)
    monkeypatch.setattr(accounts, "_now", lambda: later)
    with pytest.raises(accounts.AccountError, match="expired"):
        accounts.reset_password(token, "second-password")


def test_unknown_email_and_short_password(db):
    assert accounts.create_reset_token("nobody@example.com") is None
    accounts.sign_up("ed@example.com", "first-password")
    _, token = accounts.create_reset_token("ed@example.com")
    with pytest.raises(accounts.AccountError, match="8 characters"):
        accounts.reset_password(token, "short")


def test_reset_requests_are_throttled(db):
    accounts.sign_up("fa@example.com", "first-password")
    for _ in range(accounts.MAX_RESET_REQUESTS):
        accounts.create_reset_token("fa@example.com", "1.2.3.4")
    with pytest.raises(accounts.AccountError, match="Too many"):
        accounts.create_reset_token("fa@example.com", "1.2.3.4")
