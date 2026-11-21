"""Current item instructions shared by /trace and the app's matching projection."""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import posixpath

from .categories import is_kind_location, kind_id_from_location, suggest_kind
from .safety import is_trace_state
from .schemas import normalize_location
from .suppressions import is_suppressed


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
        resolved = kind or what.get("kind") or suggest_kind(name=what.get("name") or "", path=location)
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
            kind = (event.get("what") or {}).get("kind") or suggest_kind(
                name=(event.get("what") or {}).get("name") or "", path=normalized
            )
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
        kind = what.get("kind") or suggest_kind(name=what.get("name") or "", path=path)
        if suppressed(path, event) or is_suppressed(project_root, location=f"category:{kind}", kind=kind):
            continue
        result.append(row(event, path, legacy=True, kind=kind))
        result[-1]["action"] = "I’m not sure what to do with it. Review the recorded history to set an action."
        result[-1]["name"] = what.get("name") or Path(path).name
    return sorted(result, key=lambda item: (item.get("kind") or "", item["name"], item["id"]))
