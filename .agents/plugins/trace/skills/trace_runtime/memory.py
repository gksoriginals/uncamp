"""Memory events, current Item / Actions and decision history."""

from __future__ import annotations

import fcntl
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .core import (
    append_line,
    atomic_write_text,
    dump_frontmatter,
    event_to_frontmatter,
    frontmatter_to_event,
    load_frontmatter,
    normalize_location,
    redact_text,
    SchemaError,
    validate_memory_event,
)
from .preferences import is_suppressed
from .trash import is_trace_state


# Per-project memory: markdown notes (ADR-0007) plus JSONL export for evals.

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
    if redact and isinstance(payload.get("why"), str):
        payload["why"] = redact_text(payload["why"])
    if redact and isinstance(payload.get("recommendations"), list):
        for recommendation in payload["recommendations"]:
            if not isinstance(recommendation, dict):
                continue
            for field in ("situation", "recommendation", "scope", "evidence", "conditions", "rechecks", "sources"):
                value = recommendation.get(field)
                if isinstance(value, str):
                    recommendation[field] = redact_text(value)
                elif isinstance(value, list):
                    recommendation[field] = [redact_text(item) if isinstance(item, str) else item for item in value]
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
            current = current_items(read_events(directory))
            item_id = event["what"]["id"]
            location = event["what"]["location"]
            previous = next((row for row in current if row["id"] == item_id), None)
            if previous and event.get("correction_of") != previous["event_id"]:
                raise SchemaError("item changed since it was read; reload and reconcile the latest instruction")
            if previous and previous["location"] != location and not event.get("correction_of"):
                raise SchemaError("moving an item requires a revision of its stable what.id")
        if "status" not in event:
            event = {**event, "status": "active"}
        meta, body = event_to_frontmatter(event)
        safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(event["event_id"]))
        path = directory / f"{safe_id}.md"
        if event.get("event_type") == "item_instruction" and path.exists():
            raise SchemaError("item revisions require a new event_id; history must not be overwritten")
        atomic_write_text(path, dump_frontmatter(meta, body))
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
            event = json.loads(line)
            if event.get("event_type") == "item_instruction":
                event = validate_event(event, redact=False)
            events.append(event)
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
        event = frontmatter_to_event(meta, body)
        if event.get("event_type") == "item_instruction":
            event = validate_event(event, redact=False)
        events.append(event)
    return events


# Current item instructions shared by /trace and the app's matching projection.

def current_items(events, project_root=None):
    """Return active situation-based resource guidance, one row per stable resource."""
    corrected = {event.get("correction_of") for event in events if event.get("correction_of")}
    rows = []
    for event in events:
        if event.get("event_type") != "item_instruction":
            continue
        if event.get("schema_version") != 2:
            raise SchemaError("item_instruction schema_version must be 2")
        if event.get("event_id") in corrected or event.get("status", "active") != "active":
            continue
        what = event["what"]
        location = normalize_location(what["location"])
        if location.startswith("/") and is_trace_state(location):
            continue
        if not (location.startswith("/") or location.startswith("runtime://")):
            continue
        if is_suppressed(project_root, location=location, what_id=what["id"]):
            continue
        rows.append({
            "id": what["id"], "name": what["name"], "kind": what["kind"],
            "location": location, "event_id": event["event_id"],
            "claim": event.get("claim"), "agent": (event.get("agent") or {}).get("harness"),
            "recommendations": event["recommendations"],
        })
    return sorted(rows, key=lambda item: (item["kind"], item["name"], item["id"]))
