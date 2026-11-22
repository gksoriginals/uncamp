"""Exclusive lock for read-modify-write files.

`fcntl.flock` covers other processes. A process-local lock covers threads,
because a second `flock` in the same process is not a reliable critical section
on every host.
"""

from __future__ import annotations

import fcntl
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

_guards: dict[str, threading.Lock] = {}
_guards_lock = threading.Lock()


def lock_path(target: Path) -> Path:
    return Path(target).with_name(Path(target).name + ".lock")


def _thread_lock(path: Path) -> threading.Lock:
    key = str(path)
    with _guards_lock:
        lock = _guards.get(key)
        if lock is None:
            lock = threading.Lock()
            _guards[key] = lock
        return lock


@contextmanager
def exclusive_lock(target: Path, *, timeout: float | None = None):
    """Hold the target lock, optionally bounding a foreground hook's wait."""
    path = lock_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _thread_lock(path)
    deadline = time.monotonic() + timeout if timeout is not None else None
    if not thread_lock.acquire(timeout=timeout if timeout is not None else -1):
        raise TimeoutError(f"lock busy: {path}")
    try:
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if deadline is None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            else:
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(f"lock busy: {path}") from None
                        time.sleep(0.01)
            yield
        finally:
            os.close(fd)
    finally:
        thread_lock.release()
