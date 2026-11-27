"""Memory events, current Item / Actions and decision history."""

from __future__ import annotations

import fcntl
import json
import posixpath
import re
from collections import defaultdict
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
from .resource_kinds import is_kind_location, kind_id_from_location, recorded_kind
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
    payload.pop("decision_reasoning", None)
    if redact and isinstance(payload.get("why"), str):
        payload["why"] = redact_text(payload["why"])
    if redact and isinstance(payload.get("recommendations"), list):
        for recommendation in payload["recommendations"]:
            if not isinstance(recommendation, dict):
                continue
            for field in ("situation", "recommendation", "scope", "conditions", "rechecks"):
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


# Current item instructions shared by /trace and the app's matching projection.

def current_items(events, project_root=None):
    """Project current instructions by stable item id, not by affected path.

    Multiple findings may share one file only when each carries a distinct anchor.
    Malformed legacy collisions retain the newest item rather than multiplying rows.
    """
    corrected = {e.get("correction_of") for e in events if e.get("correction_of")}

    def order(event):
        try:
            at = datetime.fromisoformat(event.get("created", {}).get("at", "").replace("Z", "+00:00"))
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError, AttributeError):
            at = datetime.min.replace(tzinfo=timezone.utc)
        return at, event.get("event_id", "")

    def location_of(event):
        raw = ((event.get("what") or {}).get("location") or "").strip()
        if not raw:
            return ""
        try:
            return normalize_location(raw)
        except (ValueError, OSError):
            return raw

    def is_state_location(location: str) -> bool:
        return location.startswith("/") and is_trace_state(location)

    active = sorted(
        (
            e for e in events
            if e.get("event_id") not in corrected
            and e.get("status", "active") == "active"
            and not is_state_location(location_of(e))
        ),
        key=order,
    )
    kind_scoped: dict[str, dict] = {}
    instructions_by_id: dict[str, dict] = {}
    legacy_by_path: dict[str, dict] = {}
    for event in active:
        what = event.get("what") or {}
        location = location_of(event)
        if is_kind_location(location):
            if event.get("event_type") == "item_instruction":
                kind = kind_id_from_location(location) or what.get("kind") or "other"
                kind_scoped[kind] = event
            continue
        if event.get("event_type") == "item_instruction":
            if location.startswith("/") or location.startswith("runtime://"):
                instructions_by_id[what.get("id") or event.get("event_id")] = event
        elif location.startswith("/") and event.get("event_type") in {"artifact", "setup_change", "decision", "cleanup_proposal"}:
            if (event.get("cleanup") or {}).get("outcome") != "nothing_to_clean":
                legacy_by_path[posixpath.normpath(location)] = event

    # Keep single-row-per-location compatibility unless all colliding current items
    # explicitly distinguish their finding within that same file.
    by_path: dict[str, list[dict]] = defaultdict(list)
    for event in instructions_by_id.values():
        location = location_of(event)
        if location.startswith("/"):
            by_path[posixpath.normpath(location)].append(event)
    visible_ids = set(instructions_by_id)
    for path_events in by_path.values():
        if len(path_events) < 2:
            continue
        anchors = [((event.get("what") or {}).get("anchor") or "").strip() for event in path_events]
        if not all(anchors) or len(set(anchors)) != len(anchors):
            newest = max(path_events, key=order)
            visible_ids.difference_update((event.get("what") or {}).get("id") or event.get("event_id") for event in path_events)
            visible_ids.add((newest.get("what") or {}).get("id") or newest.get("event_id"))

    def suppressed(location, event):
        what = event.get("what") or {}
        return is_suppressed(
            project_root,
            location=location,
            what_id=what.get("id"),
            kind=what.get("kind"),
            name=what.get("name") or "",
        )

    def row(event, location, *, legacy=False, kind=None):
        what = event.get("what") or {}
        resolved = recorded_kind(kind or what.get("kind"))
        result = {
            "id": (location if legacy else what.get("id")) or event["event_id"],
            "name": what.get("name") or resolved,
            "action": event.get("action") or "I’m not sure what to do with it.",
            "path": location,
            "event_id": event["event_id"],
            "legacy": legacy,
            "kind": resolved,
            "why": (event.get("why") or "").strip(),
            "claim": event.get("claim"),
            "agent": (event.get("agent") or {}).get("harness"),
            "recommendations": event.get("recommendations") or [],
        }
        if what.get("anchor"):
            result["anchor"] = what["anchor"]
        if what.get("runtime_identity"):
            result["runtime_identity"] = what["runtime_identity"]
        return result

    result = []
    for kind, event in kind_scoped.items():
        location = location_of(event) or f"category:{kind}"
        if not suppressed(location, event):
            result.append(row(event, location, kind=kind))

    covered = set()
    for identity, event in instructions_by_id.items():
        location = location_of(event)
        if location.startswith("/"):
            normalized = posixpath.normpath(location)
            covered.add(normalized)
            kind = recorded_kind((event.get("what") or {}).get("kind"))
            if identity not in visible_ids:
                continue
        else:
            kind = (event.get("what") or {}).get("kind") or "other"
        if suppressed(location, event) or is_suppressed(
            project_root, location=f"category:{kind}", kind=kind
        ):
            continue
        result.append(row(event, location, kind=kind))

    for path, event in legacy_by_path.items():
        if path in covered:
            continue
        what = event.get("what") or {}
        kind = recorded_kind(what.get("kind"))
        if suppressed(path, event) or is_suppressed(project_root, location=f"category:{kind}", kind=kind):
            continue
        result.append(row(event, path, legacy=True, kind=kind))
        result[-1]["action"] = "I’m not sure what to do with it. Review the recorded history to set an action."
        result[-1]["name"] = what.get("name") or Path(path).name
    return sorted(result, key=lambda item: (item.get("kind") or "", item["name"], item["id"]))


# Append-only decision reasoning log for review (not shown in the app UI).
#
# File: `<project>/.trace/decision-log.jsonl`
#
# One JSON object per line. Skills append when they set or revise an item action.

LOG_REL = Path(".trace") / "decision-log.jsonl"


def decision_log_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / LOG_REL


def append_decision(
    project_root: Path | str,
    *,
    reasoning: str,
    action: str | None = None,
    what_id: str | None = None,
    location: str | None = None,
    name: str | None = None,
    event_id: str | None = None,
    agent: str | None = None,
    session_id: str | None = None,
    claim: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Append one reasoning record. Returns the log path."""
    text = redact_text((reasoning or "").strip())
    if not text:
        raise ValueError("reasoning must be a non-empty string")
    path = decision_log_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    row: dict[str, Any] = {
        "at": datetime.now(timezone.utc).isoformat(),
        "reasoning": text,
    }
    if action:
        row["action"] = action
    if what_id:
        row["what_id"] = what_id
    if location:
        row["location"] = location
    if name:
        row["name"] = name
    if event_id:
        row["event_id"] = event_id
    if agent:
        row["agent"] = agent
    if session_id:
        row["session_id"] = session_id
    if claim:
        row["claim"] = claim
    if extra:
        for key, value in extra.items():
            if value is not None and key not in row:
                row[key] = value
    line = json.dumps(row, ensure_ascii=False) + "\n"
    if path.is_file():
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    else:
        atomic_write_text(path, line)
    return path


def read_decisions(project_root: Path | str) -> list[dict[str, Any]]:
    path = decision_log_path(project_root)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("reasoning"):
            rows.append(obj)
    return rows


def decisions_for_item(
    project_root: Path | str,
    *,
    what_id: str | None = None,
    location: str | None = None,
) -> list[dict[str, Any]]:
    rows = read_decisions(project_root)
    out: list[dict[str, Any]] = []
    for row in rows:
        if what_id and row.get("what_id") == what_id:
            out.append(row)
            continue
        if location and row.get("location") == location:
            out.append(row)
    return out
