"""A fresh in-memory database for each test, wired into every Sensei module that opens sessions."""

import importlib

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

MODULES_WITH_SESSIONS = ["accounts", "limits", "jobs", "migrate", "notebooks", "sources", "notes", "chat", "study", "privacy", "owner"]


@pytest.fixture()
def db(monkeypatch):
    from app.db.engine import Base
    from app.sensei import accounts, limits, models, security

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    tables = [m.__table__ for m in models.ALL_TABLES] + [
        m.__table__ for m in (accounts.SenseiUser, accounts.SenseiSession, accounts.SenseiPasswordReset,
                              accounts.SenseiTaskOwner, accounts.SenseiMeta, accounts.SenseiUserStatus)]
    Base.metadata.create_all(bind=engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    for name in MODULES_WITH_SESSIONS:
        monkeypatch.setattr(importlib.import_module(f"app.sensei.{name}"), "SessionLocal", factory)
    accounts._failures.clear()
    limits._cache_at = 0.0
    limits._cache = {}
    security.limiter.reset()
    yield factory
    accounts._failures.clear()
    limits._cache_at = 0.0
