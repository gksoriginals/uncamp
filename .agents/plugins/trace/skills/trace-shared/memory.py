"""Per-project memory: markdown notes (ADR-0007) plus JSONL export for evals."""

from __future__ import annotations

import json
import fcntl
import re
from pathlib import Path
from typing import Iterable

from .frontmatter import dump_frontmatter, event_to_frontmatter, frontmatter_to_event, load_frontmatter
from .io import append_line, atomic_write_text
from .redact import redact_text
from .schemas import SchemaError, validate_memory_event


def default_memory_dir(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "memory"


def default_memory_log(project_root: Path | str) -> Path:
    """Legacy path kept for evals that still write JSONL under trace-out/."""
    return Path(project_root).expanduser().resolve() / ".trace" / "memory.jsonl"


def validate_event(event: dict, *, redact: bool = True) -> dict:
    payload = dict(event)
    if isinstance(payload.get("what"), dict):
        payload["what"] = dict(payload["what"])
    if isinstance(payload.get("cleanup"), dict):
        payload["cleanup"] = dict(payload["cleanup"])
    payload.pop("decision_reasoning", None)
    if redact and isinstance(payload.get("why"), str):
        payload["why"] = redact_text(payload["why"])
    return validate_memory_event(payload)


def _project_root_from_memory_path(path: Path) -> Path | None:
    """Infer `<project>` from `.trace/memory` or `.trace/memory.jsonl`."""
    resolved = path.expanduser().resolve()
    if resolved.name == "memory.jsonl" and resolved.parent.name == ".trace":
        return resolved.parent.parent
    if resolved.name == "memory" and resolved.parent.name == ".trace":
        return resolved.parent.parent
    if resolved.parent.name == ".trace":
        return resolved.parent.parent
    return None


def _log_decision_reasoning(
    memory_path: Path,
    raw: dict,
    event: dict,
    *,
    redact: bool = True,
) -> None:
    """Append optional decision_reasoning to `.trace/decision-log.jsonl` (not memory UI)."""
    reasoning = raw.get("decision_reasoning")
    if not isinstance(reasoning, str) or not reasoning.strip():
        return
    if event.get("event_type") != "item_instruction":
        return
    root = _project_root_from_memory_path(memory_path)
    if root is None:
        return
    from .decision_log import append_decision

    text = redact_text(reasoning) if redact else reasoning.strip()
    what = event.get("what") or {}
    agent = event.get("agent") or {}
    append_decision(
        root,
        reasoning=text,
        action=event.get("action"),
        what_id=what.get("id"),
        location=what.get("location"),
        name=what.get("name"),
        event_id=event.get("event_id"),
        agent=agent.get("harness"),
        session_id=agent.get("session_id"),
        claim=event.get("claim"),
    )


def append_events(
    log_path: Path | str,
    events: Iterable[dict],
    *,
    redact: bool = True,
) -> list[dict]:
    """Append validated events as JSONL (eval / compatibility path)."""
    path = Path(log_path).expanduser()
    written: list[dict] = []
    for raw in events:
        event = validate_event(raw, redact=redact)
        append_line(path, json.dumps(event, ensure_ascii=False, separators=(",", ":")))
        _log_decision_reasoning(path, raw, event, redact=redact)
        written.append(event)
    if not written:
        raise SchemaError("at least one memory event is required")
    return written


def write_events_markdown(memory_dir, events, *, redact=True):
    """Serialize revisions so two editors cannot silently replace the same head."""
    directory = Path(memory_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".write.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _write_events_markdown(directory, events, redact=redact)


def _write_events_markdown(
    memory_dir: Path | str,
    events: Iterable[dict],
    *,
    redact: bool = True,
) -> list[dict]:
    """Write one markdown note per event under memory_dir (product path)."""
    directory = Path(memory_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    written: list[dict] = []
    for raw in events:
        event = validate_event(raw, redact=redact)
        if event.get("event_type") == "item_instruction":
            from .items import current_items
            current = [row for row in current_items(read_events(directory)) if not row["legacy"]]
            item_id = event["what"]["id"]
            location = event["what"]["location"]
            previous = next((row for row in current if row["id"] == item_id), None)
            if previous and event.get("correction_of") != previous["event_id"]:
                raise SchemaError("item changed since it was read; reload and reconcile the latest instruction")
            if previous and previous["path"] != location and not event.get("correction_of"):
                raise SchemaError("moving an item requires a revision of its stable what.id")
            same_location = [
                row for row in current
                if row["path"] == location and row["id"] != item_id
            ]
            if same_location:
                existing_anchors = [row.get("anchor") for row in same_location]
                new_anchor = event["what"].get("anchor")
                if not new_anchor or any(not anchor for anchor in existing_anchors):
                    raise SchemaError("multiple items at one location require distinct what.anchor values")
                if new_anchor in existing_anchors:
                    raise SchemaError("what.anchor must be unique among current items at this location")
        if "status" not in event:
            event = {**event, "status": "active"}
        meta, body = event_to_frontmatter(event)
        safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(event["event_id"]))
        path = directory / f"{safe_id}.md"
        if event.get("event_type") == "item_instruction" and path.exists():
            raise SchemaError("item revisions require a new event_id; history must not be overwritten")
        atomic_write_text(path, dump_frontmatter(meta, body))
        _log_decision_reasoning(directory, raw, event, redact=redact)
        written.append(event)
    if not written:
        raise SchemaError("at least one memory event is required")
    return written


def read_events(log_path: Path | str) -> list[dict]:
    """Read JSONL log or a markdown memory directory."""
    path = Path(log_path).expanduser()
    if path.is_dir():
        return read_events_markdown(path)
    if not path.is_file():
        return []
    events: list[dict] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SchemaError(f"torn or invalid JSONL at {path}:{line_no}") from exc
    return events


def read_events_markdown(memory_dir: Path | str) -> list[dict]:
    directory = Path(memory_dir).expanduser()
    if not directory.is_dir():
        return []
    events: list[dict] = []
    for path in sorted(directory.glob("*.md")):
        meta, body = load_frontmatter(path.read_text(encoding="utf-8"))
        if not meta.get("event_id"):
            continue
        events.append(frontmatter_to_event(meta, body))
    return events


def set_event_status(memory_dir: Path | str, event_id: str, status: str) -> bool:
    directory = Path(memory_dir).expanduser()
    safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", event_id)
    path = directory / f"{safe_id}.md"
    if not path.is_file():
        return False
    meta, body = load_frontmatter(path.read_text(encoding="utf-8"))
    meta["status"] = status
    atomic_write_text(path, dump_frontmatter(meta, body))
    return True
