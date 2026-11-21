"""Fail-open diagnostics for hooks and helpers (ADR-0059 live gap 4)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path


def append_diagnostic(project_root: Path | str | None, message: str) -> None:
    """Append one line under `.trace/diagnostics.log`. Never raises to callers."""
    try:
        if project_root is None:
            return
        root = Path(project_root).expanduser().resolve()
        path = root / ".trace" / "diagnostics.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        line = f"{datetime.now(timezone.utc).isoformat()} {message.rstrip()}\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except Exception:
        return
