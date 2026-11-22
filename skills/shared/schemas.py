"""Version-1 contracts for memory events and the project index."""

from __future__ import annotations

import math
import os
from typing import Any
from pathlib import Path
from urllib.parse import unquote, urlsplit

EVENT_TYPES = frozenset({
    "artifact",
    "setup_change",
    "cleanup_outcome",
    "coverage_receipt",
    "correction",
    "lesson",
    "decision",
    "cleanup_proposal",
    "resource_behavior",  # Legacy read compatibility.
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
    if location.startswith("category:") or location.startswith("runtime://"):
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
    """Validate a version-1 memory event. Returns the same object on success."""
    event = require_mapping(event, "event")
    if event.get("schema_version") != 1:
        raise SchemaError("schema_version must be 1")
    require_nonempty_str(event.get("event_id"), "event_id")
    event_type = event.get("event_type")
    if event_type not in EVENT_TYPES:
        raise SchemaError(f"event_type must be one of {sorted(EVENT_TYPES)}")

    what = require_mapping(event.get("what"), "what")
    require_nonempty_str(what.get("id"), "what.id")
    require_nonempty_str(what.get("kind"), "what.kind")
    location = normalize_location(require_nonempty_str(what.get("location"), "what.location"))
    what["location"] = location
    if what.get("anchor") is not None:
        require_nonempty_str(what.get("anchor"), "what.anchor")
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
    action = event.get("action")
    if action is not None:
        require_nonempty_str(action, "action")
        if event_type != "item_instruction" and (len(action.split()) > 2 or len(action) > 32):
            raise SchemaError("action must be a concise label of one or two words")
    if event_type == "item_instruction":
        require_nonempty_str(what.get("name"), "what.name")
        require_nonempty_str(action, "action")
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

    if event_type == "resource_behavior":
        words = what["kind"].replace("_", " ").replace("-", " ").split()
        if not 1 <= len(words) <= 2:
            raise SchemaError("resource_behavior what.kind must be a one- or two-word category")
        if action is None:
            raise SchemaError("resource_behavior requires a concise action")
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
