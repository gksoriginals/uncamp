"""File writes, locks, frontmatter, redaction and record validation."""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit


# Atomic file helpers for skill-owned stores.

def atomic_write_text(path: Path, text: str) -> None:
    """Replace `path` by writing a temp file in the same directory, then renaming."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Replace `path` with bytes using a same-directory temporary file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def append_line(path: Path, line: str) -> None:
    """Append one line to a JSONL log. Creates parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not line.endswith("\n"):
        line = line + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


# Exclusive lock for read-modify-write files.
#
# `fcntl.flock` covers other processes. A process-local lock covers threads,
# because a second `flock` in the same process is not a reliable critical section
# on every host.

_guards: dict[str, threading.Lock] = {}
_guards_lock = threading.Lock()


def lock_path(target: Path) -> Path:
    return Path(target).with_name(Path(target).name + ".lock")


def _thread_lock(path: Path) -> threading.Lock:
    key = str(path)
    with _guards_lock:
        lock = _guards.get(key)
        if lock is None:
            lock = threading.Lock()
            _guards[key] = lock
        return lock


@contextmanager
def exclusive_lock(target: Path, *, timeout: float | None = None):
    """Hold the target lock, optionally bounding a foreground hook's wait."""
    path = lock_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _thread_lock(path)
    deadline = time.monotonic() + timeout if timeout is not None else None
    if not thread_lock.acquire(timeout=timeout if timeout is not None else -1):
        raise TimeoutError(f"lock busy: {path}")
    try:
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if deadline is None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            else:
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(f"lock busy: {path}") from None
                        time.sleep(0.01)
            yield
        finally:
            os.close(fd)
    finally:
        thread_lock.release()


# Redact secrets from skill-written text. Recipes stay explanatory, never secret-bearing.

# Patterns are deliberately narrow: known token shapes and common env assignment forms.
_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"(?i)\b(api[_-]?key|token|password|secret)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"),
)


def redact_text(text: str) -> str:
    if not text:
        return text
    redacted = text
    for pattern in _PATTERNS:
        redacted = pattern.sub("[redacted]", redacted)
    return redacted


# YAML-ish frontmatter helpers for markdown memory notes (ADR-0007).
#
# Uses a minimal subset (key: value, nested via dotted keys or JSON values)
# so skills do not require PyYAML. Complex nested objects are stored as JSON
# on a single line after the key.

def dump_frontmatter(data: dict[str, Any], body: str = "") -> str:
    lines = ["---"]
    for key, value in data.items():
        lines.append(f"{key}: {_format_value(value)}")
    lines.append("---")
    body = body or ""
    if body and not body.startswith("\n"):
        return "\n".join(lines) + "\n\n" + body.rstrip() + "\n"
    return "\n".join(lines) + "\n" + body


def load_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not match:
        return {}, text
    meta: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        meta[key.strip()] = _parse_value(raw.strip())
    return meta, match.group(2)


def event_to_frontmatter(event: dict) -> tuple[dict[str, Any], str]:
    """Serialize events. Situation-based resource guidance stays structured."""
    what = event.get("what") or {}
    agent = event.get("agent") or {}
    project = event.get("project") or {}
    created = event.get("created") or {}
    attribution = event.get("attribution")
    is_guidance = event.get("event_type") == "item_instruction"
    meta: dict[str, Any] = {
        "schema_version": event.get("schema_version", 1),
        "event_id": event.get("event_id"),
        "event_type": event.get("event_type"),
        "status": event.get("status") or "active",
        "claim": event.get("claim"),
        "what.id": what.get("id"),
        "what.name": what.get("name"),
        "what.kind": what.get("kind"),
        "what.location": what.get("location"),
        "what.bytes": what.get("bytes"),
        "what.completeness": what.get("completeness"),
        "agent.harness": agent.get("harness"),
        "agent.session_id": agent.get("session_id"),
        "project.id": project.get("id"),
        "project.consumers": project.get("consumers") or [],
        "created.at": created.get("at"),
        "created.source": created.get("source"),
        "correction_of": event.get("correction_of"),
    }
    if is_guidance:
        meta["recommendations"] = event["recommendations"]
    else:
        meta["action"] = event.get("action")
        meta["can_go_when"] = event.get("can_go_when")
        meta["evidence_ids"] = event.get("evidence_ids") or []
    if what.get("runtime_identity") is not None:
        meta["what.runtime_identity"] = what["runtime_identity"]
    if event.get("cleanup") is not None:
        meta["cleanup"] = event["cleanup"]
    if event.get("review") is not None:
        meta["review"] = event["review"]
    if event.get("resource_observation") is not None:
        meta["resource_observation"] = event["resource_observation"]
    if event.get("proposal") is not None:
        meta["proposal"] = event["proposal"]
    if event.get("approvals") is not None:
        meta["approvals"] = event["approvals"]
    if attribution:
        meta["attribution"] = attribution
    body = "" if is_guidance else (event.get("why") or "").strip() + "\n"
    return meta, body


def frontmatter_to_event(meta: dict[str, Any], body: str) -> dict:
    """Rebuild an event from frontmatter and body."""
    is_guidance = meta.get("event_type") == "item_instruction"
    event = {
        "schema_version": int(meta.get("schema_version") or 1),
        "event_id": meta.get("event_id"),
        "event_type": meta.get("event_type"),
        "status": meta.get("status") or "active",
        "what": {
            "id": meta.get("what.id"),
            "name": meta.get("what.name"),
            "kind": meta.get("what.kind"),
            "location": meta.get("what.location"),
            "bytes": meta.get("what.bytes"),
            "completeness": meta.get("what.completeness"),
        },
        "claim": meta.get("claim"),
        "agent": {
            "harness": meta.get("agent.harness"),
            "session_id": meta.get("agent.session_id"),
        },
        "project": {
            "id": meta.get("project.id"),
            "consumers": meta.get("project.consumers") or [],
        },
        "created": {
            "at": meta.get("created.at"),
            "source": meta.get("created.source"),
        },
        "correction_of": meta.get("correction_of"),
        "review": meta.get("review"),
        "resource_observation": meta.get("resource_observation"),
        "proposal": meta.get("proposal"),
    }
    if is_guidance:
        event["recommendations"] = meta.get("recommendations") or []
    else:
        event["action"] = meta.get("action")
        event["why"] = body.strip()
        event["can_go_when"] = meta.get("can_go_when")
        event["evidence_ids"] = meta.get("evidence_ids") or []
    if meta.get("what.runtime_identity") is not None:
        event["what"]["runtime_identity"] = meta["what.runtime_identity"]
    if meta.get("cleanup") is not None:
        event["cleanup"] = meta["cleanup"]
    if meta.get("approvals") is not None:
        event["approvals"] = meta["approvals"]
    if meta.get("attribution"):
        event["attribution"] = meta["attribution"]
    return event


def _format_value(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        if "\n" in value or value[:1] in "[{":
            return json.dumps(value, ensure_ascii=False)
        return value
    return json.dumps(value, ensure_ascii=False)


def _parse_value(raw: str) -> Any:
    if raw == "null" or raw == "~" or raw == "":
        return None
    if raw == "true":
        return True
    if raw == "false":
        return False
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    if raw.startswith("{") or raw.startswith("[") or raw.startswith('"'):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


# Version-1 contracts for memory events and the project index.

EVENT_TYPES = frozenset({
    "artifact",
    "setup_change",
    "cleanup_outcome",
    "coverage_receipt",
    "correction",
    "lesson",
    "decision",
    "cleanup_proposal",
    "item_instruction",
    "resource_observation",
})
CLAIMS = frozenset({"observed", "inferred", "verified"})
CREATED_SOURCES = frozenset({"observed", "inferred", "discovered"})
COMPLETENESS = frozenset({"known", "partial", "unknown"})


class SchemaError(ValueError):
    pass


def require_mapping(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise SchemaError(f"{label} must be an object")
    return value


def require_nonempty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{label} must be a non-empty string")
    return value


def require_list(value: Any, label: str) -> list:
    if not isinstance(value, list):
        raise SchemaError(f"{label} must be a list")
    return value


def normalize_location(location: str) -> str:
    """Expand home-relative paths while preserving typed Trace locations."""
    if location.startswith("runtime://"):
        return location
    if location.startswith("~/"):
        return os.path.normpath(str(Path(location).expanduser().absolute()))
    if not location.startswith("/"):
        # Preserve validation compatibility for legacy relative artifact notes.
        # New Item / Actions require canonical absolute paths; projections and
        # safety operations do not treat relative locations as actionable paths.
        return location
    return os.path.normpath(location)


def _validate_runtime_identity(value: Any, label: str) -> dict:
    identity = require_mapping(value, label)
    kind = require_nonempty_str(identity.get("kind"), f"{label}.kind")
    identifier = require_nonempty_str(identity.get("id"), f"{label}.id")
    if kind == "process":
        require_nonempty_str(identity.get("started_at"), f"{label}.started_at")
        executable = require_nonempty_str(identity.get("executable"), f"{label}.executable")
        if not executable.startswith("/"):
            raise SchemaError(f"{label}.executable must be an absolute executable path")
    elif "started_at" in identity and identity["started_at"] is not None:
        require_nonempty_str(identity["started_at"], f"{label}.started_at")
    if "name" in identity and identity["name"] is not None:
        require_nonempty_str(identity["name"], f"{label}.name")
    return {"kind": kind, "id": identifier, **{
        key: identity[key] for key in ("started_at", "executable", "name")
        if identity.get(key) is not None
    }}


def _validate_runtime_location(location: str, identity: dict, label: str) -> None:
    parsed = urlsplit(location)
    if parsed.scheme != "runtime" or not parsed.netloc or not parsed.path.strip("/"):
        raise SchemaError(f"{label} must use runtime://<kind>/<id>")
    if parsed.query or parsed.fragment or "@" in parsed.netloc or ":" in parsed.netloc:
        raise SchemaError(f"{label} runtime URI must not contain query, fragment, credentials, or port")
    if parsed.netloc != identity["kind"] or unquote(parsed.path.strip("/")) != identity["id"]:
        raise SchemaError(f"{label} must match its runtime identity kind and id")


def validate_memory_event(event: dict) -> dict:
    """Validate an event. Situation-based resource guidance uses schema version 2."""
    event = require_mapping(event, "event")
    require_nonempty_str(event.get("event_id"), "event_id")
    event_type = event.get("event_type")
    if event_type not in EVENT_TYPES:
        raise SchemaError(f"event_type must be one of {sorted(EVENT_TYPES)}")
    expected_version = 2 if event_type == "item_instruction" else 1
    if event.get("schema_version") != expected_version:
        raise SchemaError(f"{event_type} schema_version must be {expected_version}")

    what = require_mapping(event.get("what"), "what")
    unsupported_what = what.keys() - {"id", "name", "kind", "location", "bytes", "completeness", "runtime_identity"}
    if unsupported_what:
        raise SchemaError(f"unsupported resource identity fields: {', '.join(sorted(unsupported_what))}")
    require_nonempty_str(what.get("id"), "what.id")
    require_nonempty_str(what.get("kind"), "what.kind")
    location = normalize_location(require_nonempty_str(what.get("location"), "what.location"))
    what["location"] = location
    runtime_identity = what.get("runtime_identity")
    if runtime_identity is not None:
        runtime_identity = _validate_runtime_identity(runtime_identity, "what.runtime_identity")
        what["runtime_identity"] = runtime_identity
    if location.startswith("runtime://"):
        if runtime_identity is None:
            raise SchemaError("runtime item locations require what.runtime_identity")
        _validate_runtime_location(location, runtime_identity, "what.location")
    elif runtime_identity is not None:
        raise SchemaError("what.runtime_identity requires a runtime:// location")
    if event_type == "item_instruction":
        allowed = {
            "schema_version", "event_id", "event_type", "status", "claim", "what",
            "agent", "project", "created", "correction_of", "recommendations", "approvals",
            "review", "resource_observation", "proposal", "cleanup", "attribution",
        }
        extra = event.keys() - allowed
        if extra:
            raise SchemaError(f"unsupported resource guidance fields: {', '.join(sorted(extra))}")
        require_nonempty_str(what.get("name"), "what.name")
        require_nonempty_str(what.get("kind"), "what.kind")
        if not (location.startswith("/") or location.startswith("runtime://")):
            raise SchemaError("resource guidance requires an exact filesystem or runtime location")
        recommendations = require_list(event.get("recommendations"), "recommendations")
        if not recommendations:
            raise SchemaError("recommendations must contain at least one situation")
        for index, recommendation in enumerate(recommendations):
            label = f"recommendations[{index}]"
            recommendation = require_mapping(recommendation, label)
            expected_fields = {"situation", "recommendation", "scope", "conditions", "rechecks", "evidence", "sources"}
            missing = expected_fields - recommendation.keys()
            extra = recommendation.keys() - expected_fields
            if missing:
                raise SchemaError(f"{label} missing fields: {', '.join(sorted(missing))}")
            if extra:
                raise SchemaError(f"{label} unsupported fields: {', '.join(sorted(extra))}")
            for field in ("situation", "recommendation", "scope", "evidence"):
                require_nonempty_str(recommendation.get(field), f"{label}.{field}")
            for field in ("conditions", "rechecks", "sources"):
                values = require_list(recommendation.get(field), f"{label}.{field}")
                for value_index, value in enumerate(values):
                    require_nonempty_str(value, f"{label}.{field}[{value_index}]")
            if not recommendation.get("sources"):
                raise SchemaError(f"{label}.sources must be non-empty")
        approvals = event.get("approvals")
        if approvals is not None:
            if not isinstance(approvals, list):
                raise SchemaError("approvals must be a list")
            for entry in approvals:
                if not isinstance(entry, dict):
                    raise SchemaError("approvals entries must be objects")
                if not str(entry.get("path") or entry.get("location") or "").strip():
                    raise SchemaError("approvals[].path is required")
                if not str(entry.get("fingerprint") or entry.get("expected_fingerprint") or "").strip():
                    raise SchemaError("approvals[].fingerprint is required")
    else:
        action = event.get("action")
        if action is not None:
            require_nonempty_str(action, "action")
            if len(action.split()) > 2 or len(action) > 32:
                raise SchemaError("action must be a concise label of one or two words")
    if event_type != "item_instruction" and event.get("recommendations"):
        raise SchemaError("recommendations belong to item_instruction events")
    observation = event.get("resource_observation")
    if event_type == "resource_observation":
        observation = require_mapping(observation, "resource_observation")
        require_nonempty_str(observation.get("scope"), "resource_observation.scope")
        require_nonempty_str(observation.get("observed_at"), "resource_observation.observed_at")
        require_nonempty_str(observation.get("source"), "resource_observation.source")
        attribution = observation.get("attribution")
        if attribution is not None and attribution not in {"host", "project_process", "session", "unknown"}:
            raise SchemaError(
                "resource_observation.attribution must be host, project_process, session, or unknown"
            )
        readings = require_list(observation.get("readings"), "resource_observation.readings")
        if not readings:
            raise SchemaError("resource_observation.readings must not be empty")
        dimensions = {
            "cpu",
            "gpu",
            "memory",
            "temperature",
            "battery",
            "processes",
            "ports",
            "containers",
            "simulators",
            "disk",
            "tokens",
            "energy",
        }
        for index, reading in enumerate(readings):
            reading = require_mapping(reading, f"resource_observation.readings[{index}]")
            if reading.get("dimension") not in dimensions:
                raise SchemaError(f"resource_observation.readings[{index}].dimension is invalid")
            require_nonempty_str(reading.get("name"), f"resource_observation.readings[{index}].name")
            value = reading.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise SchemaError(f"resource_observation.readings[{index}].value must be numeric")
            if isinstance(value, float) and not math.isfinite(value):
                raise SchemaError(f"resource_observation.readings[{index}].value must be finite")
            require_nonempty_str(reading.get("unit"), f"resource_observation.readings[{index}].unit")
            qualifier = reading.get("qualifier")
            if qualifier is not None:
                require_nonempty_str(qualifier, f"resource_observation.readings[{index}].qualifier")
    elif observation is not None:
        raise SchemaError("resource_observation belongs to resource_observation events")
    if "bytes" in what and what["bytes"] is not None and not isinstance(what["bytes"], int):
        raise SchemaError("what.bytes must be an int or null")
    if "completeness" in what and what["completeness"] is not None:
        if what["completeness"] not in COMPLETENESS:
            raise SchemaError("what.completeness must be known, partial, unknown, or absent")

    if event_type != "item_instruction":
        require_nonempty_str(event.get("why"), "why")
    claim = event.get("claim")
    if claim not in CLAIMS:
        raise SchemaError("claim must be observed, inferred, or verified")

    agent = require_mapping(event.get("agent"), "agent")
    require_nonempty_str(agent.get("harness"), "agent.harness")
    require_nonempty_str(agent.get("session_id"), "agent.session_id")

    project = require_mapping(event.get("project"), "project")
    require_nonempty_str(project.get("id"), "project.id")
    consumers = project.get("consumers")
    if consumers is not None:
        require_list(consumers, "project.consumers")

    created = require_mapping(event.get("created"), "created")
    require_nonempty_str(created.get("at"), "created.at")
    if created.get("source") not in CREATED_SOURCES:
        raise SchemaError("created.source must be observed, inferred, or discovered")

    if event_type != "item_instruction":
        require_nonempty_str(event.get("can_go_when"), "can_go_when")
        evidence = require_list(event.get("evidence_ids"), "evidence_ids")
        attribution = event.get("attribution") if isinstance(event.get("attribution"), dict) else {}
        # Unattributed bytes may cite nothing when every checked source is a trap or empty.
        if not evidence and attribution.get("label") != "unattributed":
            raise SchemaError("evidence_ids must be non-empty")
    if "correction_of" not in event:
        raise SchemaError("correction_of is required (use null when not a correction)")
    correction = event.get("correction_of")
    if correction is not None and (not isinstance(correction, str) or not correction.strip()):
        raise SchemaError("correction_of must be a non-empty string or null")
    cleanup = event.get("cleanup")
    if cleanup is not None:
        require_mapping(cleanup, "cleanup")
        if event_type != "cleanup_outcome":
            raise SchemaError("cleanup belongs to cleanup_outcome events")
        outcome = cleanup.get("outcome")
        if outcome not in {
            "moved",
            "restored",
            "kept",
            "kept_always",
            "skipped",
            "failed",
            "nothing_to_clean",
            "tool_removed",
            "stopped",
            "stopped_default",
            "restarted",
        }:
            raise SchemaError("invalid cleanup.outcome")
        require_nonempty_str(cleanup.get("operation_id"), "cleanup.operation_id")
        if outcome == "moved":
            require_nonempty_str(cleanup.get("trash_destination"), "cleanup.trash_destination")
        if outcome == "tool_removed":
            # Report-class removals that did not go through macOS Trash (ADR-0010 / ADR-0053).
            require_nonempty_str(cleanup.get("tool"), "cleanup.tool")
            if cleanup.get("trash_destination"):
                raise SchemaError("tool_removed must not claim a trash_destination")
        if outcome in {"stopped", "stopped_default", "restarted"} and what.get("bytes") not in (None, 0):
            raise SchemaError("stopped workload outcomes cannot claim reclaimed bytes")
        runtime = cleanup.get("runtime_identity")
        if outcome in {"stopped", "stopped_default", "restarted"}:
            if runtime is None:
                raise SchemaError("stopped outcomes require cleanup.runtime_identity")
            runtime = _validate_runtime_identity(runtime, "cleanup.runtime_identity")
            cleanup["runtime_identity"] = runtime
            if not location.startswith("runtime://"):
                raise SchemaError("stopped outcomes require a runtime:// what.location")
            _validate_runtime_location(location, runtime, "what.location")
            if what.get("runtime_identity") != runtime:
                raise SchemaError("stopped outcome identity must match what.runtime_identity")
        elif runtime is not None:
            raise SchemaError("cleanup.runtime_identity is only valid for stopped outcomes")
        if what.get("bytes") is not None and what["bytes"] < 0:
            raise SchemaError("cleanup bytes must be nonnegative")
        for key in ("bytes_moved_to_trash", "free_space_before", "free_space_after"):
            value = cleanup.get(key)
            if value is not None and (not isinstance(value, int) or value < 0):
                raise SchemaError(f"cleanup.{key} must be a nonnegative int")
        delta = cleanup.get("free_space_delta_bytes")
        if delta is not None and not isinstance(delta, int):
            raise SchemaError("cleanup.free_space_delta_bytes must be an int")
        only_copy = cleanup.get("only_copy_in_trash")
        if only_copy is not None and not isinstance(only_copy, bool):
            raise SchemaError("cleanup.only_copy_in_trash must be a bool")
        rescued = cleanup.get("rescued_copy_kept")
        if rescued is not None and not isinstance(rescued, bool):
            raise SchemaError("cleanup.rescued_copy_kept must be a bool")

        if outcome == "nothing_to_clean":
            if what.get("bytes") not in (None, 0):
                raise SchemaError("nothing_to_clean cannot claim cleaned bytes")
            if cleanup.get("scope_complete") is not True:
                raise SchemaError("nothing_to_clean requires a completed inspection")
            paths = require_list(cleanup.get("reviewed_paths"), "cleanup.reviewed_paths")
            if not paths or any(not isinstance(path, str) or not path.strip() for path in paths):
                raise SchemaError("nothing_to_clean requires the inspected paths")
    review = event.get("review")
    if review is not None:
        review = require_mapping(review, "review")
        if event_type != "coverage_receipt":
            raise SchemaError("review belongs to coverage_receipt events")
        if review.get("status") not in {"completed", "partial", "failed"}:
            raise SchemaError("review.status must be completed, partial, or failed")
        require_list(review.get("inspected"), "review.inspected")
        require_list(review.get("unreviewed"), "review.unreviewed")
        if review["status"] == "completed" and review["unreviewed"]:
            raise SchemaError("completed review cannot contain unreviewed scope")
    proposal = event.get("proposal")
    if proposal is not None:
        proposal = require_mapping(proposal, "proposal")
        if event_type != "cleanup_proposal":
            raise SchemaError("proposal belongs to cleanup_proposal events")
        require_nonempty_str(proposal.get("action"), "proposal.action")
        if proposal["action"] != "move_to_trash":
            raise SchemaError("unsupported proposal action")
        require_nonempty_str(proposal.get("reason"), "proposal.reason")
        if claim != "verified":
            raise SchemaError("cleanup proposal must have verified evidence")
    return event


def validate_index(document: dict) -> dict:
    document = require_mapping(document, "index")
    if document.get("schema_version") != 1:
        raise SchemaError("index schema_version must be 1")
    projects = require_list(document.get("projects"), "projects")
    for i, project in enumerate(projects):
        project = require_mapping(project, f"projects[{i}]")
        require_nonempty_str(project.get("id"), f"projects[{i}].id")
        # ADR-0007: memory_dir preferred; memory_log kept for older rows
        mem = project.get("memory_dir") or project.get("memory_log")
        require_nonempty_str(mem, f"projects[{i}].memory_dir")
        if "roots" in project:
            require_list(project.get("roots"), f"projects[{i}].roots")
        if "opt_out" in project and not isinstance(project["opt_out"], bool):
            raise SchemaError(f"projects[{i}].opt_out must be a bool")
    return document


# Bounds for point measurements and agent-facing output (ADR-0070).

MIN_HEALTH_WINDOW_SECONDS = 15
HOOK_DEDUPE_BUCKET_SECONDS = 2
HOOK_PROCESS_PROBE_TIMEOUT_SECONDS = 0.2
HOOK_QUEUE_LOCK_TIMEOUT_SECONDS = 0.15
STOP_GRACE_SECONDS = 0.4
START_FOOTPRINT_BUDGET_SECONDS = 2.0
END_FOOTPRINT_BUDGET_SECONDS = 3.0
FOOTPRINT_ENTRY_TIMEOUT_SECONDS = 0.75
FOOTPRINT_DEEP_DIRECTORY_ENTRIES = 256
FOOTPRINT_STORED_DIRECTORY_CHILDREN = 32
TRACE_TMP_RETENTION_SECONDS = 7 * 24 * 60 * 60
TRACE_TMP_LOG_MAX_BYTES = 256 * 1024
BRIEF_STDOUT_BYTES = 4096
FORMATS_TOPIC_STDOUT_BYTES = 2048
COMPACT_STDOUT_BYTES = 1024
# SessionStart context stays in every later model turn, so it has its own cap.
WAKE_CONTEXT_BYTES = 512
SESSION_SMOKE_STDOUT_BYTES = 8 * 1024

NOISE = {
    "disk_bytes": (64 * 1024, 0.01),
    "memory_bytes": (8 * 1024 * 1024, 0.05),
    "cpu_percent": (2, 0.10),
}


def metric_off(key: str, before: int, after: int) -> bool:
    absolute, relative = NOISE.get(key, (0, 0))
    return after - before > max(absolute, abs(before) * relative)
