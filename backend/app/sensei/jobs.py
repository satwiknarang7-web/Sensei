"""The background job queue.

Two lanes:
- "video": reading YouTube videos is slow and memory-hungry, so only `concurrent_videos` run at once
  (2 by default). Extra videos are never refused: they wait, and students see their place in line.
- "light": PDFs, web pages, pasted text and study tools; a few run at once.

Jobs live in the database, so a restart doesn't lose them: anything that was running when the server
stopped goes back to the front of the queue (up to MAX_ATTEMPTS tries).
"""

import threading
import time
import traceback
from typing import Callable, Dict, Optional

from sqlalchemy import update

from app.db.engine import SessionLocal
from app.sensei import limits, models
from app.utils.logger import get_logger

logger = get_logger(__name__)

LIGHT_WORKERS = 3
MAX_ATTEMPTS = 3
# Workers sleep until work is added (this is one process, so enqueue wakes them directly).
# The rare fallback check is long on purpose: frequent database polling would keep Neon's free
# database awake all day and use up its monthly compute hours.
IDLE_SECONDS = 1800

# kind -> handler(job_id, target_id, user_id). Handlers update their source/output themselves.
_handlers: Dict[str, Callable[[str, str, str], None]] = {}
_lanes: Dict[str, str] = {}
_threads: list = []
_stop = threading.Event()
_wake = threading.Condition()
_changes = 0  # bumped on every notify, so a worker never sleeps through work added a moment ago
_claim_lock = threading.Lock()
_seq_lock = threading.Lock()
_last_seq = 0


def _next_seq() -> int:
    """Nanosecond time, bumped so it never repeats even when the clock ticks coarsely (Windows)."""
    global _last_seq
    with _seq_lock:
        _last_seq = max(time.time_ns(), _last_seq + 1)
        return _last_seq  # one server process (Render free tier), so this keeps the video slot count exact


class JobCancelled(Exception):
    """Raised inside a handler (via check_cancelled) when the student cancelled the job."""


def _notify() -> None:
    global _changes
    with _wake:
        _changes += 1
        _wake.notify_all()


def register(kind: str, lane: str, handler: Callable[[str, str, str], None]) -> None:
    if lane not in ("video", "light"):
        raise ValueError("lane must be video or light")
    _handlers[kind] = handler
    _lanes[kind] = lane


def enqueue(kind: str, user_id: str, target_id: str) -> str:
    if kind not in _handlers:
        raise ValueError(f"No handler for job kind {kind}")
    db = SessionLocal()
    try:
        job = models.Job(lane=_lanes[kind], kind=kind, user_id=user_id, target_id=target_id, seq=_next_seq())
        db.add(job)
        db.commit()
        job_id = job.id
    finally:
        db.close()
    _notify()
    return job_id


def position(job_id: str) -> Optional[int]:
    """1 = next in line. None when the job isn't waiting (running, finished or unknown)."""
    db = SessionLocal()
    try:
        job = db.get(models.Job, job_id)
        if not job or job.status != "queued":
            return None
        ahead = (db.query(models.Job)
                 .filter(models.Job.lane == job.lane, models.Job.status == "queued",
                         models.Job.seq < job.seq)
                 .count())
        return ahead + 1
    finally:
        db.close()


def latest_for_target(target_id: str) -> Optional[models.Job]:
    db = SessionLocal()
    try:
        return (db.query(models.Job).filter_by(target_id=target_id)
                .order_by(models.Job.seq.desc()).first())
    finally:
        db.close()


def queue_positions(target_ids: list) -> Dict[str, int]:
    """Place in line for each target that is waiting, in one pass (for listing a notebook)."""
    if not target_ids:
        return {}
    db = SessionLocal()
    try:
        waiting = (db.query(models.Job)
                   .filter(models.Job.status == "queued")
                   .order_by(models.Job.seq.asc()).all())
    finally:
        db.close()
    seen: Dict[str, int] = {}
    result: Dict[str, int] = {}
    wanted = set(target_ids)
    for job in waiting:
        seen[job.lane] = seen.get(job.lane, 0) + 1
        if job.target_id in wanted and job.target_id not in result:
            result[job.target_id] = seen[job.lane]
    return result


def cancel(target_id: str, user_id: str) -> bool:
    """Cancel waiting or running work for a target. A running job stops at its next check."""
    db = SessionLocal()
    try:
        changed = db.execute(
            update(models.Job)
            .where(models.Job.target_id == target_id, models.Job.user_id == user_id,
                   models.Job.status.in_(("queued", "running")))
            .values(status="cancelled", finished_at=models.now())
        ).rowcount
        db.commit()
        return bool(changed)
    finally:
        db.close()


def check_cancelled(job_id: str) -> None:
    """Handlers call this between steps so a cancel takes effect quickly."""
    db = SessionLocal()
    try:
        job = db.get(models.Job, job_id)
        if job is None or job.status == "cancelled":
            raise JobCancelled()
    finally:
        db.close()


def _claim(lane: str) -> Optional[models.Job]:
    """Take the oldest waiting job in a lane, if a slot is free. Safe with several workers."""
    with _claim_lock:
        return _claim_locked(lane)


def _claim_locked(lane: str) -> Optional[models.Job]:
    db = SessionLocal()
    try:
        if lane == "video":
            running = db.query(models.Job).filter_by(lane="video", status="running").count()
            if running >= limits.get("concurrent_videos"):
                return None
        job = (db.query(models.Job).filter_by(lane=lane, status="queued")
               .order_by(models.Job.seq.asc()).first())
        if job is None:
            return None
        claimed = db.execute(
            update(models.Job)
            .where(models.Job.id == job.id, models.Job.status == "queued")
            .values(status="running", started_at=models.now(), attempts=models.Job.attempts + 1)
        ).rowcount
        db.commit()
        if not claimed:
            return None
        db.refresh(job)
        db.expunge(job)
        return job
    finally:
        db.close()


def _finish(job_id: str, status: str, error: Optional[str] = None) -> None:
    db = SessionLocal()
    try:
        db.execute(
            update(models.Job)
            .where(models.Job.id == job_id, models.Job.status == "running")
            .values(status=status, error=(error or None) and error[:2000], finished_at=models.now())
        )
        db.commit()
    finally:
        db.close()


def run_one(lane: str) -> bool:
    """Run the next job in a lane. Returns False when there was nothing to do (used by tests too)."""
    job = _claim(lane)
    if job is None:
        return False
    handler = _handlers.get(job.kind)
    if handler is None:
        _finish(job.id, "failed", f"No handler for {job.kind}")
        return True
    try:
        handler(job.id, job.target_id, job.user_id)
        _finish(job.id, "done")
    except JobCancelled:
        logger.info(f"[jobs] {job.kind} {job.target_id} cancelled")
    except Exception as exc:
        logger.error(f"[jobs] {job.kind} {job.target_id} failed: {exc}\n{traceback.format_exc()}")
        _finish(job.id, "failed", str(exc))
    finally:
        _notify()  # a slot freed up
    return True


def _worker(lane: str) -> None:
    while not _stop.is_set():
        with _wake:
            seen = _changes
        try:
            if run_one(lane):
                continue
        except Exception as exc:  # database hiccup: keep the worker alive, try again soon
            logger.error(f"[jobs] worker error: {exc}")
            _stop.wait(5)
            continue
        with _wake:
            if not _stop.is_set() and _changes == seen:
                _wake.wait(IDLE_SECONDS)


def recover() -> None:
    """After a restart: put interrupted jobs back in line, or fail them after too many tries."""
    db = SessionLocal()
    try:
        for job in db.query(models.Job).filter_by(status="running").all():
            if job.attempts >= MAX_ATTEMPTS:
                job.status, job.error, job.finished_at = "failed", "Stopped too many times", models.now()
            else:
                job.status, job.started_at = "queued", None
        db.commit()
    finally:
        db.close()


def start() -> None:
    if _threads:
        return
    recover()
    _stop.clear()
    lanes = ["video"] * limits.LIMITS["concurrent_videos"][2] + ["light"] * LIGHT_WORKERS
    for i, lane in enumerate(lanes):
        t = threading.Thread(target=_worker, args=(lane,), name=f"sensei-{lane}-{i}", daemon=True)
        t.start()
        _threads.append(t)
    logger.info(f"[jobs] queue started ({len(lanes)} workers; video slots follow the concurrent_videos limit)")


def stop() -> None:
    _stop.set()
    _notify()
