"""Drain Trace hook-queue hints for a project (Full enact wake-up)."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

from .project_root import trace_project_root


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _rotate(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rotated = path.with_name(path.name + ".drain-" + uuid.uuid4().hex)
    try:
        path.rename(rotated)
    except FileNotFoundError:
        return []
    try:
        return _read_jsonl(rotated)
    finally:
        rotated.unlink(missing_ok=True)


def _belongs(row: dict[str, Any], root: Path) -> bool:
    root_s = str(root.resolve())
    proj = row.get("project")
    if not proj:
        return True
    try:
        p = Path(str(proj)).expanduser().resolve()
    except OSError:
        return False
    if str(p) == root_s or str(p).startswith(root_s + os.sep):
        return True
    try:
        return str(trace_project_root(p)) == root_s
    except OSError:
        return False


def drain_hooks(
    project_root: Path | str | None = None,
    *,
    home: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Drain home + project hook queues; keep rows for this Trace project."""
    root = trace_project_root(project_root)
    home_path = Path(home or os.environ.get("TRACE_HOME", Path.home() / ".trace")).expanduser()
    rows: list[dict[str, Any]] = []
    for path in (home_path / "hook-queue.jsonl", root / ".trace" / "hook-queue.jsonl"):
        for row in _rotate(path):
            if _belongs(row, root):
                rows.append(row)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        key = f"{row.get('enqueued_at')}|{row.get('event')}|{row.get('host')}|{row.get('project')}"
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out
