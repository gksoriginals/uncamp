"""Host identity contract (ADR-0073).

Accept session, conversation, then thread IDs, in snake_case/camelCase or
as {session|conversation|thread: {id: ...}}. An explicit host value wins
against a CLI alias. A headless process uses its host environment or a
local ID derived from its process-session identity. No project-wide active
session is inferred, since multiple coding sessions can share a checkout.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from .file_lock import exclusive_lock
from .io import atomic_write_text
from .session_contract import session_file, workloads_file

ID_FIELDS = ("session", "conversation", "thread")
ENV_FIELDS = ("CODEX_THREAD_ID", "CURSOR_SESSION_ID", "CLAUDE_SESSION_ID", "TRACE_SESSION_ID")


def _id(value) -> str:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value and len(value) <= 512 and not any(ord(char) < 32 for char in value):
            return value
    return ""


def payload_ids(payload: dict) -> list[str]:
    keys = {re.sub(r"[_-]", "", key).lower(): value for key, value in payload.items()}
    values = []
    for field in ID_FIELDS:
        nested = keys.get(field)
        value = _id(keys.get(field + "id")) or (_id(nested.get("id")) if isinstance(nested, dict) else "")
        if value and value not in values:
            values.append(value)
    return values


def env_id() -> str:
    return next((value for key in ENV_FIELDS if (value := _id(os.environ.get(key)))), "")


def _identity(row) -> dict:
    return {"pid": row.pid, "pgid": row.pgid, "started_at": row.started_at, "birth": row.birth}


def process_context(rows) -> tuple[dict | None, str]:
    """Identify the nearest enclosing process-group leader by kernel facts."""
    by_pid = {row.pid: row for row in rows}
    row = by_pid.get(os.getpid())
    try:
        session_pid = os.getsid(0)
    except OSError:
        session_pid = 0
    lineage = set()
    anchor = None
    while row and row.pid > 1 and row.pid not in lineage:
        lineage.add(row.pid)
        if row.pid != os.getpid() and row.pid == row.pgid and anchor is None:
            anchor = _identity(row)
        row = by_pid.get(row.ppid)
    session = by_pid.get(session_pid)
    scope = anchor or (_identity(session) if session else None)
    evidence = (scope["pid"], scope["started_at"], scope["pgid"]) if scope else (os.getppid(), os.getpgrp())
    key = "local-" + hashlib.sha256(repr(evidence).encode()).hexdigest()[:24]
    return anchor, key


def _binding_path(root: Path, key: str) -> Path:
    return root / ".trace" / "sessions" / ".bindings" / f"{key}.json"


def _binding(path: Path) -> list[str]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result if isinstance(result, list) else []
    except (OSError, ValueError):
        return []


def bind_host(root: Path, key: str, host: str) -> None:
    path = _binding_path(root, key)
    with exclusive_lock(path):
        previous = _binding(path)
        if host not in previous:
            atomic_write_text(path, json.dumps([*previous, host]) + "\n")


def cli_identity(root: Path, requested: str | None, rows) -> tuple[str, list[str], dict | None]:
    anchor, key = process_context(rows)
    bound = _binding(_binding_path(root, key))
    explicit = env_id()
    if explicit:
        chosen = explicit
    elif requested in bound or (requested and session_file(root, requested).is_file()):
        chosen = requested
    elif len(bound) == 1 and not session_file(root, key).is_file():
        chosen = bound[0]
    elif requested and workloads_file(root, requested).is_file():
        chosen = requested  # Recover notes written before ADR-0073.
    else:
        chosen = key
    aliases = [value for value in (requested, key) if value and value != chosen]
    return chosen, aliases, anchor
