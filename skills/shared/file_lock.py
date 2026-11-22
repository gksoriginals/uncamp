"""Exclusive lock for read-modify-write files.

`fcntl.flock` covers other processes. A process-local lock covers threads,
because a second `flock` in the same process is not a reliable critical section
on every host.
"""

from __future__ import annotations

import fcntl
import os
import threading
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
def exclusive_lock(target: Path):
    """Hold an exclusive lock for `target` (lock file is `target.name + '.lock'`)."""
    path = lock_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _thread_lock(path)
    with thread_lock:
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
