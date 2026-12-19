"""Sensei v2 data: notebooks, their sources, chat, study tools, the job queue and usage.

JSON fields are stored as text so the same code runs on Postgres (Neon) and SQLite (tests, local).
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Index, Integer, LargeBinary, String, Text

from app.db.engine import Base, get_engine


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(timezone.utc)


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads(text: str | None, default: Any = None) -> Any:
    if not text:
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


class Notebook(Base):
    __tablename__ = "sensei_notebooks"
    id = Column(String(32), primary_key=True, default=new_id)
    user_id = Column(String(36), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    emoji = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


SOURCE_KINDS = ("youtube", "pdf", "text", "web")
# queued -> processing -> ready | failed | cancelled
SOURCE_STATUSES = ("queued", "processing", "ready", "failed", "cancelled")


class Source(Base):
    __tablename__ = "sensei_sources"
    id = Column(String(32), primary_key=True, default=new_id)
    notebook_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    title = Column(String(300), nullable=False)
    url = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="queued")
    progress = Column(String(200), nullable=True)  # human-readable step, e.g. "Watching the video"
    error = Column(Text, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    pages = Column(Integer, nullable=True)
    # youtube: {"segments":[{start,end,text}], "sections":[...], "language":..}; others: {"text": ...}
    content = Column(Text, nullable=True)
    meta = Column(Text, nullable=True)  # JSON: cover, channel, video_id ...
    size_bytes = Column(Integer, nullable=False, default=0)
    selected = Column(Boolean, nullable=False, default=True)  # ticked: used by chat and study tools
    upload = Column(LargeBinary, nullable=True)  # an uploaded PDF, kept only until it has been read
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class Figure(Base):
    """A frame grabbed from a video (a diagram or slide), stored in the database so it survives restarts."""
    __tablename__ = "sensei_figures"
    id = Column(String(32), primary_key=True, default=new_id)
    source_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    figure_key = Column(String(32), nullable=False)  # the f_001 id used in notes
    t = Column(Integer, nullable=False)
    caption = Column(Text, nullable=True)
    info = Column(Text, nullable=True)  # JSON: type, description, on_screen_text, importance
    mime = Column(String(32), nullable=False, default="image/jpeg")
    data = Column(LargeBinary, nullable=True)  # None when the frame couldn't be grabbed (link only)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


OUTPUT_KINDS = ("notes", "flashcards", "quiz", "mindmap")


class Output(Base):
    """Something made by a study tool: notes, flashcards, a quiz or a mind map."""
    __tablename__ = "sensei_outputs"
    id = Column(String(32), primary_key=True, default=new_id)
    notebook_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    title = Column(String(300), nullable=False)
    source_ids = Column(Text, nullable=False, default="[]")
    status = Column(String(16), nullable=False, default="queued")
    content = Column(Text, nullable=True)  # Markdown for notes, JSON for the others
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


class ChatMessage(Base):
    __tablename__ = "sensei_chat_messages"
    id = Column(String(32), primary_key=True, default=new_id)
    notebook_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    role = Column(String(16), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    citations = Column(Text, nullable=True)  # JSON list
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


class UserNote(Base):
    __tablename__ = "sensei_user_notes"
    id = Column(String(32), primary_key=True, default=new_id)
    notebook_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    title = Column(String(300), nullable=False, default="Untitled note")
    body = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class StudyProgress(Base):
    """A student's flashcard and quiz results for one output."""
    __tablename__ = "sensei_study_progress"
    id = Column(String(32), primary_key=True, default=new_id)
    user_id = Column(String(36), nullable=False, index=True)
    output_id = Column(String(32), nullable=False, index=True)
    data = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


JOB_STATUSES = ("queued", "running", "done", "failed", "cancelled")


class Job(Base):
    """Background work. Saved in the database so a restart doesn't lose queued work."""
    __tablename__ = "sensei_jobs"
    id = Column(String(32), primary_key=True, default=new_id)
    lane = Column(String(16), nullable=False)  # "video" (limited slots) or "light"
    kind = Column(String(32), nullable=False)  # handler name, e.g. "source.youtube"
    user_id = Column(String(36), nullable=False, index=True)
    target_id = Column(String(32), nullable=False, index=True)  # the source or output it works on
    seq = Column(BigInteger, nullable=False)  # strictly increasing: the order of the queue
    status = Column(String(16), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


Index("ix_sensei_jobs_lane_status_seq", Job.lane, Job.status, Job.seq)


class UsageEvent(Base):
    """Counts what each student used today (generations, chat messages) for the daily limits."""
    __tablename__ = "sensei_usage_events"
    id = Column(String(32), primary_key=True, default=new_id)
    user_id = Column(String(36), nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    day = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD (UTC)
    units = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


class AppSetting(Base):
    """Settings the owner can change in the dashboard (limits, sign-up mode)."""
    __tablename__ = "sensei_app_settings"
    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


ALL_TABLES = [Notebook, Source, Figure, Output, ChatMessage, UserNote, StudyProgress, Job, UsageEvent, AppSetting]


def init() -> None:
    Base.metadata.create_all(bind=get_engine(), tables=[m.__table__ for m in ALL_TABLES])
