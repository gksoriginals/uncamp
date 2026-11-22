"""Host hook inbox and durable Decide-later queues."""

from __future__ import annotations

import json
import os
from contextlib import ExitStack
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
from .session import (
    HOOK_DEDUPE_BUCKET_SECONDS,
    HOOK_QUEUE_LOCK_TIMEOUT_SECONDS,
    parse_stamp,
    payload_ids,
)


# Drain Trace hook-queue hints for a project (Full enact wake-up).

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
    for queue in (home_root / "hook-queue.jsonl", root / ".trace" / "hook-queue.jsonl"):
        append_record(queue, record)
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
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with open(path, "a", encoding="utf-8", opener=_open_private) as handle:
            handle.write(line)


def _open_private(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.unlink(missing_ok=True)
        return
    atomic_write_text(path, "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows))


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
    if str(p) == root_s:
        return True
    try:
        return str(trace_project_root(p)) == root_s
    except OSError:
        return False


def hook_event(payload: dict, fallback: str) -> str:
    """Keep the host's declared event spelling. Classify only when consuming."""
    value = payload.get("hook_event_name") or payload.get("hookEventName") or payload.get("event")
    return value.strip() if isinstance(value, str) and value.strip() else fallback


def event_key(event: Any) -> str:
    return str(event or "").strip().lower().replace("_", "-").replace("-", "")


def _meta(row: dict) -> dict:
    value = row.get("meta")
    return value if isinstance(value, dict) else {}


def is_end(row: dict) -> bool:
    return event_key(hook_event(_meta(row), row.get("event", ""))) in {"stop", "sessionend"}


def cue_session(row: dict) -> str:
    ids = payload_ids(_meta(row))
    return str(row.get("session_id") or (ids[0] if ids else ""))


def cue_key(row: dict) -> tuple:
    event = event_key(hook_event(_meta(row), row.get("event", "")))
    time = str(row.get("enqueued_at") or "")
    stamp = parse_stamp(time)
    bucket = int(stamp.timestamp()) // HOOK_DEDUPE_BUCKET_SECONDS if stamp else time
    path = _meta(row).get("changed_path")
    return row.get("project"), event, cue_session(row), bucket, path


def _dedupe(rows: list[dict]) -> list[dict]:
    unique = {}
    for row in rows:
        key = cue_key(row)
        if key not in unique or row.get("status") == "handled":
            unique[key] = row
    return list(unique.values())


def _paths(root: Path, home: Path | str | None) -> tuple[Path, Path, Path]:
    home_root = Path(home or os.environ.get("TRACE_HOME", Path.home() / ".trace")).expanduser()
    return (home_root / "hook-queue.jsonl", root / ".trace" / "hook-queue.jsonl",
            root / ".trace" / "pending-cues.jsonl")


def list_pending_for_project(project_root: Path | str, *, home: Path | str | None = None) -> list[dict]:
    root = trace_project_root(project_root)
    home_queue, local_queue, inbox = _paths(root, home)
    rows = [row for row in _read_jsonl(home_queue) if _belongs(row, root)]
    rows.extend(_read_jsonl(local_queue))
    rows.extend(_read_jsonl(inbox))
    return [row for row in _dedupe(rows) if row.get("status") != "handled"]


def enqueue_hook(project_root: Path, home: Path, record: dict) -> bool:
    """Deduplicate both copies and a recent handled receipt under the drain locks."""
    home_queue, local_queue, inbox = _paths(project_root, home)
    with ExitStack() as locks:
        locked = []
        for path in (home_queue, local_queue, inbox):
            try:
                locks.enter_context(exclusive_lock(path, timeout=HOOK_QUEUE_LOCK_TIMEOUT_SECONDS))
                locked.append(path)
            except OSError:
                continue
        incoming = cue_key(record)
        for path in locked:
            for row in _read_jsonl(path):
                existing = cue_key(row)
                if existing == incoming:
                    return False
                # A duplicate may straddle the edge of consecutive buckets.
                if existing[:3] == incoming[:3] and existing[4:] == incoming[4:]:
                    before, after = parse_stamp(row.get("enqueued_at")), parse_stamp(record.get("enqueued_at"))
                    if before and after and abs((after - before).total_seconds()) < HOOK_DEDUPE_BUCKET_SECONDS:
                        return False
        for path in locked:
            if path == inbox:
                continue
            try:
                with open(path, "a", encoding="utf-8", opener=_open_private) as handle:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            except OSError:
                continue
    return True


def _transfer(project_root, home, *, handoff=False, consume=None) -> list[dict]:
    root = trace_project_root(project_root)
    home_queue, project_queue, inbox = _paths(root, home)
    with ExitStack() as locks:
        try:
            locks.enter_context(exclusive_lock(home_queue))
            home_lines = [(line, _decode(line)) for line in _lines(home_queue)]
        except (OSError, UnicodeError):
            home_lines = []
        locks.enter_context(exclusive_lock(project_queue))
        local_rows = _read_jsonl(project_queue)
        locks.enter_context(exclusive_lock(inbox))
        inbox_rows = _read_jsonl(inbox)
        mine = [row for _, row in home_lines if row is not None and _belongs(row, root)]
        queued = _dedupe([*mine, *local_rows])
        if consume is None:
            if handoff and queued:
                _write_jsonl(inbox, _dedupe([*inbox_rows, *queued]))
            selected = queued
        else:
            incoming = _dedupe([*inbox_rows, *queued])
            handled = [row for row in incoming if row.get("status") != "handled" and consume(row)]
            handled_keys = {cue_key(row) for row in handled}
            if handled or queued:
                _write_jsonl(inbox, [dict(row, status="handled") if cue_key(row) in handled_keys else row
                                     for row in incoming])
            selected = handled
        # Handoff is durable before either source is shortened. Other projects'
        # rows are never deduplicated, normalized, or drained as a side effect.
        if mine:
            others = "".join(line for line, row in home_lines if row is None or not _belongs(row, root))
            if others:
                atomic_write_text(home_queue, others)
            else:
                home_queue.unlink(missing_ok=True)
        if local_rows:
            _write_jsonl(project_queue, [])
        return selected


def drain_hooks(project_root: Path | str | None = None, *, home: Path | str | None = None) -> list[dict]:
    return _transfer(project_root, home)


def handoff_stranded(project_root: Path | str | None = None, *, home: Path | str | None = None) -> list[dict]:
    return _transfer(project_root, home, handoff=True)


def consume_pending(project_root, *, home=None, session_ids=None, include_unscoped=False,
                    review=False, before=None) -> list[dict]:
    """Mark only the cues whose handling this entry point actually performed."""
    def matches(row):
        identifier = cue_session(row)
        if not identifier and include_unscoped:
            return True
        if review and (not is_end(row) or not row.get("lifecycle")):
            return True
        stamp = parse_stamp(row.get("enqueued_at"))
        return bool(session_ids and identifier in session_ids and is_end(row)
                    and (before is None or stamp is None or stamp <= before))

    return _transfer(project_root, home, consume=matches)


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


# Decide-later markdown companion; JSON is canonical for tooling.

def default_queue_md_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "decide-later.md"


def write_queue_markdown(path: Path | str, items: list[dict]) -> list[dict]:
    """Human-readable summary only. Does not round-trip complex fields through YAML."""
    validated = [validate_queue_item(dict(item)) for item in items]
    path = Path(path).expanduser()
    body_lines = [
        "---",
        "schema_version: 1",
        "canonical: decide-later.json",
        "---",
        "",
        "# Decide later (deferred answers)",
        "",
        "Prefer asking in the coding agent. This file is a thin mirror of `decide-later.json`.",
        "",
    ]
    for item in validated:
        body_lines.append(f"## {item['id']} ({item['status']})")
        body_lines.append(f"- action: {item['action']}")
        body_lines.append(f"- why: {item['why_doubtful']}")
        body_lines.append(f"- would resolve: {item['would_resolve']}")
        if item.get("bytes") is not None:
            body_lines.append(f"- bytes: {item['bytes']}")
        body_lines.append("")
    atomic_write_text(path, "\n".join(body_lines).rstrip() + "\n")
    return validated


def load_queue_markdown(path: Path | str) -> list[dict]:
    path = Path(path).expanduser()
    if path.suffix == ".json":
        return load_queue(path)
    sibling = path.with_suffix(".json")
    if sibling.is_file():
        return load_queue(sibling)
    if not path.is_file():
        return []
    from .core import load_frontmatter

    meta, _body = load_frontmatter(path.read_text(encoding="utf-8"))
    items = meta.get("items") or []
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except json.JSONDecodeError:
            items = []
    return [validate_queue_item(dict(item)) for item in items]


def write_both(project_root: Path | str, items: list[dict]) -> list[dict]:
    """Write json (canonical) then markdown summary."""
    root = Path(project_root).expanduser().resolve() / ".trace"
    validated = write_queue(root / "decide-later.json", items)
    write_queue_markdown(root / "decide-later.md", validated)
    return validated
