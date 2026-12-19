"""Who a piece of work is running for, and with which Gemini key.

Set with ``acting_as(...)`` around a note job (it runs in a worker thread, so the
values must be set inside that thread). Everything that talks to Gemini reads
the key from here, so each user's jobs use that user's own key.
"""

import contextlib
import contextvars
from typing import Iterator, Optional

_user_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("sensei_user_id", default=None)
_gemini_key: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("sensei_gemini_key", default=None)


@contextlib.contextmanager
def acting_as(user_id: Optional[str], gemini_key: Optional[str]) -> Iterator[None]:
    t1 = _user_id.set(user_id)
    t2 = _gemini_key.set(gemini_key)
    try:
        yield
    finally:
        _user_id.reset(t1)
        _gemini_key.reset(t2)


def current_user_id() -> Optional[str]:
    return _user_id.get()


def current_gemini_key() -> Optional[str]:
    return _gemini_key.get()
