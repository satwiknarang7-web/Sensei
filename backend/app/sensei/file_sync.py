"""Keep BiliNote's on-disk files in the database.

BiliNote stores notes, task status, settings and screenshots as files. Hosts such
as Hugging Face Spaces wipe the disk on every restart, so when DATABASE_URL points
at Postgres (e.g. Neon) this module:

1. restores all saved files to disk at startup, and
2. runs a background thread that copies new or changed files to the database
   every few seconds and removes rows for files that were deleted.

With SQLite (local use) it does nothing.
"""

import os
import threading
import time
from pathlib import Path
from typing import Dict, Tuple

from sqlalchemy import text

from app.db.engine import DATABASE_URL, get_engine
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Directories (relative to the backend working directory) that must survive restarts.
SYNC_DIRS = ["note_results", "config", "static"]
MAX_FILE_BYTES = int(os.getenv("SENSEI_SYNC_MAX_FILE_BYTES", str(10 * 1024 * 1024)))
INTERVAL_SECONDS = float(os.getenv("SENSEI_SYNC_INTERVAL_SECONDS", "5"))
SKIP_SUFFIXES = (".tmp", ".part", ".lock")

_state: Dict[str, Tuple[float, int]] = {}
_lock = threading.Lock()
_stop = threading.Event()
_thread: threading.Thread | None = None


def enabled() -> bool:
    return not DATABASE_URL.startswith("sqlite") and os.getenv("SENSEI_FILE_SYNC", "true").lower() != "false"


def _ensure_table() -> None:
    with get_engine().begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS sensei_files ("
            " path TEXT PRIMARY KEY,"
            " content BYTEA NOT NULL,"
            " mtime DOUBLE PRECISION NOT NULL,"
            " size BIGINT NOT NULL,"
            " updated_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        ))


def _scan() -> Dict[str, Tuple[float, int]]:
    found: Dict[str, Tuple[float, int]] = {}
    for d in SYNC_DIRS:
        root = Path(d)
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.name.endswith(SKIP_SUFFIXES):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size > MAX_FILE_BYTES:
                continue
            found[p.as_posix()] = (st.st_mtime, st.st_size)
    return found


def restore() -> int:
    """Write every stored file back to disk. Returns the number restored."""
    if not enabled():
        return 0
    _ensure_table()
    restored = 0
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT path, content, mtime FROM sensei_files")).fetchall()
    for path, content, mtime in rows:
        p = Path(path)
        try:
            if p.exists() and p.stat().st_mtime >= mtime:
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(bytes(content))
            os.utime(p, (mtime, mtime))
            restored += 1
        except OSError as exc:
            logger.warning(f"[sensei-sync] could not restore {path}: {exc}")
    with _lock:
        _state.clear()
        _state.update(_scan())
    logger.info(f"[sensei-sync] restored {restored} files from the database ({len(rows)} stored)")
    return restored


def sync_once() -> None:
    if not enabled():
        return
    current = _scan()
    with _lock:
        changed = [p for p, sig in current.items() if _state.get(p) != sig]
        deleted = [p for p in _state if p not in current]
    if not changed and not deleted:
        return
    with get_engine().begin() as conn:
        for p in changed:
            try:
                data = Path(p).read_bytes()
            except OSError:
                continue
            mtime, size = current[p]
            conn.execute(
                text(
                    "INSERT INTO sensei_files (path, content, mtime, size, updated_at)"
                    " VALUES (:path, :content, :mtime, :size, now())"
                    " ON CONFLICT (path) DO UPDATE SET content = EXCLUDED.content,"
                    " mtime = EXCLUDED.mtime, size = EXCLUDED.size, updated_at = now()"
                ),
                {"path": p, "content": data, "mtime": mtime, "size": size},
            )
        for p in deleted:
            conn.execute(text("DELETE FROM sensei_files WHERE path = :path"), {"path": p})
    with _lock:
        for p in changed:
            _state[p] = current[p]
        for p in deleted:
            _state.pop(p, None)


def _loop() -> None:
    while not _stop.wait(INTERVAL_SECONDS):
        try:
            sync_once()
        except Exception as exc:  # keep the thread alive (e.g. Neon waking up)
            logger.warning(f"[sensei-sync] sync failed, will retry: {exc}")


def start() -> None:
    global _thread
    if not enabled() or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="sensei-file-sync", daemon=True)
    _thread.start()
    logger.info(f"[sensei-sync] background sync every {INTERVAL_SECONDS}s")


def stop() -> None:
    _stop.set()
    try:
        sync_once()
    except Exception as exc:
        logger.warning(f"[sensei-sync] final sync failed: {exc}")
