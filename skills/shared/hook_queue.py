"""Drain Trace hook-queue hints for a project (Full enact wake-up).

The home queue `~/.trace/hook-queue.jsonl` is shared across projects. Draining
one project must rewrite other projects' rows back (ADR-0052).
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .file_lock import exclusive_lock
from .io import atomic_write_text
from .project_root import trace_project_root
from .project_scope import skills_may_act


def enqueue_setup_review(
    project_root: Path | str,
    *,
    changed_path: str,
    host: str = "unknown",
    session_id: str = "",
    home: Path | str | None = None,
) -> dict[str, Any] | None:
    """Queue an agent-observed setup-file change; inspect and decide in the harness."""
    root = trace_project_root(project_root)
    if not (root / ".trace").is_dir() or not skills_may_act(root):
        return None
    relative = Path(changed_path)
    if relative.is_absolute() or not relative.parts or relative.as_posix() == "." or ".." in relative.parts:
        raise ValueError("changed_path must be a project-relative path")
    if ".trace" in relative.parts:
        raise ValueError("Trace state is not a setup review target")
    resolved_root = root.resolve()
    resolved_target = (root / relative).resolve(strict=False)
    if resolved_target != resolved_root and resolved_root not in resolved_target.parents:
        raise ValueError("changed_path resolves outside the project")
    now = datetime.now(timezone.utc).isoformat()
    meta = {"changed_path": relative.as_posix()}
    if session_id:
        meta["session_id"] = session_id[:200]
    record = {
        "schema_version": 1,
        "kind": "hook",
        "event": "setup-file-change",
        "host": host or "unknown",
        "project": str(root),
        "enqueued_at": now,
        "meta": meta,
        "note": "agent-observed setup edit; review in the coding harness; no scan or action",
    }
    home_root = Path(home or (Path.home() / ".trace")).expanduser()
    line_record = record
    for queue in (home_root / "hook-queue.jsonl", root / ".trace" / "hook-queue.jsonl"):
        append_record(queue, line_record)
    try:
        from .coverage_ledger import record_cue

        record_cue(root, session_id=session_id, host=host, event="setup-file-change", enqueued_at=now, meta=meta)
    except OSError:
        pass
    return record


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


def append_record(path: Path, record: dict[str, Any]) -> None:
    """Append one JSON object while holding the queue lock.

    Drain holds the same lock across its read and rewrite, so an append cannot
    land in a file that is about to be replaced.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    payload = line.encode("utf-8")
    with exclusive_lock(path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.unlink(missing_ok=True)
        return
    body = "\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows) + "\n"
    atomic_write_text(path, body)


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
    """True only when the row is clearly for this Trace project.

    Rows with no project field stay in the shared queue (rewritten back).
    """
    root_s = str(root.resolve())
    proj = row.get("project")
    if not proj:
        return False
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


def _normalize_event(event: Any) -> str:
    text = str(event or "").strip().lower().replace("_", "")
    # Headless Cursor fires sessionEnd and never stop. Both are one session-end cue.
    if text in {"stop", "sessionend"}:
        return "session-end"
    return text


def list_pending_for_project(
    project_root: Path | str,
    *,
    home: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Read pending hook cues for a project without draining."""
    root = trace_project_root(project_root)
    home_root = Path(home or (Path.home() / ".trace")).expanduser()
    rows: list[dict[str, Any]] = []
    for path in (home_root / "hook-queue.jsonl", root / ".trace" / "hook-queue.jsonl"):
        for row in _read_jsonl(path):
            if _belongs(row, root):
                rows.append(row)
    return _dedupe(rows)


def _session_key(row: dict[str, Any]) -> str:
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    for key in ("session_id", "sessionId", "conversation_id", "thread_id"):
        value = meta.get(key) if isinstance(meta, dict) else None
        if value:
            return str(value)
    # Fall back to second-precision enqueue time so plugin+project duplicates collapse.
    enqueued = str(row.get("enqueued_at") or "")
    return enqueued[:19]


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse exact duplicates and plugin+project double-fires for the same session cue."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        exact = f"{row.get('enqueued_at')}|{row.get('event')}|{row.get('host')}|{row.get('project')}"
        event = _normalize_event(row.get("event"))
        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
        path_key = f"|{meta.get('changed_path')}" if event == "setup-file-change" else ""
        wake = f"{event}|{row.get('project')}|{_session_key(row)}{path_key}"
        if exact in seen or wake in seen:
            continue
        seen.add(exact)
        seen.add(wake)
        out.append(row)
    return out


def drain_hooks(
    project_root: Path | str | None = None,
    *,
    home: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Drain cues for this project; rewrite other projects' home-queue rows."""
    root = trace_project_root(project_root)
    home_path = Path(home or os.environ.get("TRACE_HOME", Path.home() / ".trace")).expanduser()
    kept_for_project: list[dict[str, Any]] = []

    home_queue = home_path / "hook-queue.jsonl"
    with exclusive_lock(home_queue):
        home_rows = _read_jsonl(home_queue)
        others = [row for row in home_rows if not _belongs(row, root)]
        mine = [row for row in home_rows if _belongs(row, root)]
        kept_for_project.extend(mine)
        # Other projects' rows are rewritten before the lock is released.
        _write_jsonl(home_queue, _dedupe(others))

    project_queue = root / ".trace" / "hook-queue.jsonl"
    with exclusive_lock(project_queue):
        kept_for_project.extend(_read_jsonl(project_queue))
        _write_jsonl(project_queue, [])

    return _dedupe(kept_for_project)


def handoff_stranded(
    project_root: Path | str | None = None,
    *,
    home: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Drain cues and keep them in the project inbox so they survive no open session."""
    root = trace_project_root(project_root)
    rows = drain_hooks(root, home=home)
    if not rows:
        return []
    inbox = root / ".trace" / "pending-cues.jsonl"
    for row in rows:
        append_record(inbox, row)
    return rows
