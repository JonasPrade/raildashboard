"""Limit failed logins per user name.

Counts failed attempts in a sliding window; once the limit is reached the
login answers 429 until the oldest failure leaves the window. A successful
login clears the counter. The state lives in the process (the backend runs a
small fixed number of workers), so the effective limit is at most the
configured one times the number of workers.
"""

from __future__ import annotations

import threading
import time
from collections import deque

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60

_failures: dict[str, deque[float]] = {}
_lock = threading.Lock()


def _key(username: str) -> str:
    return username.strip().lower()[:256]


def _prune(entries: deque[float], now: float) -> None:
    while entries and now - entries[0] >= WINDOW_SECONDS:
        entries.popleft()


def retry_after(username: str) -> int | None:
    """Seconds until another attempt is allowed, or None if one is allowed now."""
    now = time.monotonic()
    key = _key(username)
    with _lock:
        entries = _failures.get(key)
        if entries is None:
            return None
        _prune(entries, now)
        if not entries:
            del _failures[key]
            return None
        if len(entries) < MAX_FAILURES:
            return None
        return max(1, int(WINDOW_SECONDS - (now - entries[0])) + 1)


def record_failure(username: str) -> None:
    now = time.monotonic()
    with _lock:
        entries = _failures.setdefault(_key(username), deque())
        _prune(entries, now)
        entries.append(now)


def reset(username: str | None = None) -> None:
    """Forget the failures of one user name, or of all (tests)."""
    with _lock:
        if username is None:
            _failures.clear()
        else:
            _failures.pop(_key(username), None)
