"""Coverage receipts and hook diagnostics."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Cue-to-run coverage ledger (ADR-0057).

LEDGER_NAME = "coverage-ledger.jsonl"


def ledger_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / LEDGER_NAME


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _session_id(meta: dict[str, Any] | None, row: dict[str, Any] | None = None) -> str:
    meta = meta or {}
    row = row or {}
    for key in ("session_id", "sessionId", "conversation_id", "thread_id"):
        value = meta.get(key) or row.get(key)
        if value not in (None, ""):
            return str(value)[:200]
    return ""


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def record_cue(
    project_root: Path | str,
    *,
    session_id: str,
    host: str,
    event: str,
    enqueued_at: str | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Record that a wake-up cue was enqueued. Fail-open callers should catch OSError."""
    root = Path(project_root).expanduser().resolve()
    sid = (session_id or "").strip() or _session_id(meta)
    row = {
        "schema_version": 1,
        "kind": "cue",
        "status": "pending",
        "session_id": sid or "unknown",
        "host": host or "unknown",
        "event": event or "stop",
        "project": str(root),
        "enqueued_at": enqueued_at or _now(),
        "recorded_at": _now(),
    }
    if meta:
        row["meta"] = {k: meta[k] for k in list(meta)[:8]}
    _append(ledger_path(root), row)


def record_pass(
    project_root: Path | str,
    *,
    session_ids: list[str] | None = None,
    host: str = "unknown",
    source: str = "full_pass",
    status: str = "completed",
    drained: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Mark a Trace skill pass. Follows pending cues for the given / drained sessions."""
    root = Path(project_root).expanduser().resolve()
    ids: set[str] = set()
    for sid in session_ids or []:
        if sid and sid != "unknown":
            ids.add(str(sid))
    for row in drained or []:
        sid = _session_id(row.get("meta") if isinstance(row.get("meta"), dict) else {}, row)
        if sid and sid != "unknown":
            ids.add(sid)
    if not ids:
        ids.add("unknown")
    path = ledger_path(root)
    followed_at = _now()
    for sid in sorted(ids):
        _append(
            path,
            {
                "schema_version": 1,
                "kind": "pass",
                "status": status,
                "session_id": sid,
                "host": host,
                "source": source,
                "recorded_at": followed_at,
                "project": str(root),
            },
        )
        _append(
            path,
            {
                "schema_version": 1,
                "kind": "cue_follow",
                "status": "followed",
                "session_id": sid,
                "source": source,
                "recorded_at": followed_at,
                "project": str(root),
            },
        )
    return {"ok": True, "followed_sessions": sorted(ids), "ledger": str(path)}


def _read_rows(project_root: Path | str) -> list[dict[str, Any]]:
    path = ledger_path(project_root)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            rows.append(data)
    return rows


def coverage_summary(project_root: Path | str) -> dict[str, Any]:
    """Pending cues (no follow yet) vs followed sessions — observability for miss rates."""
    root = Path(project_root).expanduser().resolve()
    rows = _read_rows(root)
    pending: dict[str, dict[str, Any]] = {}
    followed: set[str] = set()
    passes = 0
    for row in rows:
        kind = row.get("kind")
        sid = str(row.get("session_id") or "unknown")
        if kind == "cue" and row.get("status") == "pending":
            pending[sid] = row
        elif kind in {"pass", "cue_follow"}:
            followed.add(sid)
            if kind == "pass":
                passes += 1
            pending.pop(sid, None)
    still_pending = [
        {
            "session_id": sid,
            "host": row.get("host"),
            "event": row.get("event"),
            "enqueued_at": row.get("enqueued_at"),
        }
        for sid, row in sorted(pending.items(), key=lambda item: str(item[1].get("enqueued_at") or ""))
        if sid not in followed
    ]
    return {
        "schema_version": 1,
        "kind": "coverage_summary",
        "project_root": str(root),
        "pending_cues": len(still_pending),
        "followed_sessions": len(followed),
        "pass_rows": passes,
        "pending": still_pending[:50],
        "note": (
            "Pending cues mean a wake-up was enqueued and no Trace full_pass/session-end "
            "has marked a follow yet. Trace never empties this ledger automatically."
        ),
    }


# Fail-open diagnostics for hooks and helpers (ADR-0059).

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
