"""Agent setup cues and durable Decide-later queues."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import (
    atomic_write_text,
    exclusive_lock,
    require_list,
    require_mapping,
    require_nonempty_str,
    SchemaError,
)
from .project_root import skills_may_act, trace_project_root


def enqueue_setup_review(
    project_root: Path | str,
    *,
    changed_path: str,
    host: str = "unknown",
    session_id: str = "",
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
        "kind": "setup-cue",
        "event": "setup-file-change",
        "host": host or "unknown",
        "project": str(root),
        "enqueued_at": now,
        "meta": meta,
        "note": "agent-observed setup edit; review in the coding harness; no scan or action",
    }
    inbox = root / ".trace" / "pending-cues.jsonl"
    with exclusive_lock(inbox):
        for previous in reversed(_read_jsonl(inbox)):
            if previous.get("status") == "handled" or previous.get("meta") != meta:
                continue
            if previous.get("host") == record["host"] and previous.get("event") == record["event"]:
                return previous
        _append_record(inbox, record)
    try:
        from .coverage_ledger import record_cue

        record_cue(root, session_id=session_id, host=host, event="setup-file-change", enqueued_at=now, meta=meta)
    except OSError:
        pass
    return record


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True) if path.is_file() else []


def _decode(line: str) -> dict | None:
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _read_jsonl(path: Path) -> list[dict]:
    return [row for line in _lines(path) if (row := _decode(line)) is not None]


def append_record(path: Path, record: dict[str, Any]) -> None:
    """Append under the same lock used for the atomic drain rewrite."""
    with exclusive_lock(path):
        _append_record(path, record)


def _append_record(path: Path, record: dict[str, Any]) -> None:
    with open(path, "a", encoding="utf-8", opener=_open_private) as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _open_private(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)


def consume_pending(project_root: Path | str) -> list[dict]:
    """Mark agent-reported setup cues handled. Read older local setup cues too."""
    state = trace_project_root(project_root) / ".trace"
    inbox = state / "pending-cues.jsonl"
    with exclusive_lock(inbox):
        current = _read_jsonl(inbox)
        legacy = _read_jsonl(state / "hook-queue.jsonl")
        cues = {}
        for row in [*legacy, *current]:
            if row.get("event") == "setup-file-change":
                key = (row.get("enqueued_at"), json.dumps(row.get("meta"), sort_keys=True))
                cues[key] = row
        pending = [row for row in cues.values() if row.get("status") != "handled"]
        if pending:
            atomic_write_text(inbox, "".join(
                json.dumps({**row, "status": "handled"}, ensure_ascii=False) + "\n"
                for row in cues.values()
            ))
        return pending


# Durable Decide-later queue (version 1). Dedupes by id; repeats update evidence.

QUEUE_STATUSES = frozenset({"open", "planned", "deferred", "kept", "resolved", "stale"})


def default_queue_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "decide-later.json"


def validate_queue_item(item: dict) -> dict:
    item = require_mapping(item, "queue item")
    if item.get("schema_version") != 1:
        raise SchemaError("queue schema_version must be 1")
    for key in (
        "id", "project_id", "agent", "session_id", "artifact_id", "action",
        "why_doubtful", "completeness", "would_resolve", "first_observed", "last_observed",
    ):
        require_nonempty_str(item.get(key), key)
    if item.get("status") not in QUEUE_STATUSES:
        raise SchemaError(f"status must be one of {sorted(QUEUE_STATUSES)}")
    evidence = require_list(item.get("evidence_ids"), "evidence_ids")
    if not evidence:
        raise SchemaError("evidence_ids must be non-empty")
    if "bytes" not in item:
        raise SchemaError("bytes is required (null when unknown)")
    if item["bytes"] is not None and not isinstance(item["bytes"], int):
        raise SchemaError("bytes must be an int or null")
    return item


def load_queue(path: Path | str) -> list[dict]:
    path = Path(path).expanduser()
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items") or []
    else:
        items = data
    require_list(items, "items")
    return [validate_queue_item(item) for item in items]


def upsert_items(path: Path | str, items: list[dict]) -> list[dict]:
    """Merge items by id. A repeat updates evidence and last_observed; no duplicate ids."""
    path = Path(path).expanduser()
    existing = {item["id"]: item for item in load_queue(path)}
    for raw in items:
        item = validate_queue_item(dict(raw))
        prior = existing.get(item["id"])
        if prior is None:
            existing[item["id"]] = item
            continue
        merged = dict(prior)
        merged["last_observed"] = item["last_observed"]
        merged["why_doubtful"] = item["why_doubtful"]
        merged["would_resolve"] = item["would_resolve"]
        merged["status"] = item.get("status") or prior.get("status")
        merged["bytes"] = item["bytes"] if "bytes" in item else prior.get("bytes")
        merged["completeness"] = item.get("completeness") or prior.get("completeness")
        evidence = list(dict.fromkeys([*(prior.get("evidence_ids") or []), *(item.get("evidence_ids") or [])]))
        merged["evidence_ids"] = evidence
        if item.get("first_observed"):
            merged["first_observed"] = prior.get("first_observed") or item["first_observed"]
        existing[item["id"]] = validate_queue_item(merged)
    ordered = list(existing.values())
    payload = {"items": ordered}
    atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return ordered


def write_queue(path: Path | str, items: list[dict]) -> list[dict]:
    """Replace the queue file with the given items (still validated and unique)."""
    validated = [validate_queue_item(dict(item)) for item in items]
    ids = [item["id"] for item in validated]
    if len(ids) != len(set(ids)):
        raise SchemaError("queue ids must be unique")
    path = Path(path).expanduser()
    atomic_write_text(path, json.dumps({"items": validated}, indent=2, ensure_ascii=False) + "\n")
    return validated
