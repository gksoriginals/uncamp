"""Current item instructions shared by /trace and the app's matching projection."""
from datetime import datetime, timezone
from pathlib import Path
import posixpath

from .categories import is_kind_location, kind_id_from_location, suggest_kind
from .safety import is_trace_state
from .suppressions import is_suppressed


def current_items(events, project_root=None):
    corrected = {e.get("correction_of") for e in events if e.get("correction_of")}

    def order(event):
        try:
            at = datetime.fromisoformat(event.get("created", {}).get("at", "").replace("Z", "+00:00"))
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            at = datetime.min.replace(tzinfo=timezone.utc)
        return at, event.get("event_id", "")

    def is_state_location(location: str) -> bool:
        if not location or is_kind_location(location):
            return False
        return location.startswith("/") and is_trace_state(location)

    active = sorted(
        (
            e
            for e in events
            if e.get("event_id") not in corrected
            and e.get("status", "active") == "active"
            and not is_state_location((e.get("what") or {}).get("location") or "")
        ),
        key=order,
    )
    kind_scoped = {}
    instructions, legacy = {}, {}
    for e in active:
        what = e.get("what") or {}
        location = what.get("location", "") or ""
        if is_kind_location(location):
            if e.get("event_type") != "item_instruction":
                continue
            kind = kind_id_from_location(location) or what.get("kind") or "other"
            kind_scoped[kind] = e
            continue
        path = posixpath.normpath(location) if location else ""
        if not path.startswith("/"):
            continue
        if e.get("event_type") == "item_instruction":
            instructions[path] = e
        elif e.get("event_type") in {"artifact", "setup_change", "decision", "cleanup_proposal"}:
            if (e.get("cleanup") or {}).get("outcome") != "nothing_to_clean":
                legacy[path] = e

    def suppressed(location, event):
        what = event.get("what") or {}
        return is_suppressed(
            project_root,
            location=location,
            what_id=what.get("id"),
            kind=what.get("kind"),
            name=what.get("name") or "",
        )

    result = []
    for kind, e in kind_scoped.items():
        loc = (e.get("what") or {}).get("location") or f"category:{kind}"
        if suppressed(loc, e):
            continue
        what = e.get("what") or {}
        result.append(
            {
                "id": what.get("id") or e["event_id"],
                "name": what.get("name") or kind,
                "action": e.get("action") or "I’m not sure what to do with it.",
                "path": loc,
                "event_id": e["event_id"],
                "legacy": False,
                "kind": kind,
                "why": (e.get("why") or "").strip(),
                "claim": e.get("claim"),
                "agent": (e.get("agent") or {}).get("harness"),
            }
        )

    covered = set(instructions)
    for e in instructions.values():
        what = e.get("what") or {}
        path = posixpath.normpath(what.get("location", ""))
        kind = what.get("kind") or suggest_kind(name=what.get("name") or "", path=path)
        if suppressed(path, e):
            continue
        # Omit path rows that merely inherit a suppressed or present kind policy with same action
        # when kind-scoped exists — simplified: omit if kind is suppressed via category.
        if is_suppressed(project_root, location=f"category:{kind}", kind=kind):
            continue
        result.append(
            {
                "id": what.get("id") or e["event_id"],
                "name": what.get("name") or "Item",
                "action": e.get("action") or "I’m not sure what to do with it.",
                "path": what.get("location"),
                "event_id": e["event_id"],
                "legacy": False,
                "kind": kind,
                "why": (e.get("why") or "").strip(),
                "claim": e.get("claim"),
                "agent": (e.get("agent") or {}).get("harness"),
            }
        )
    for path, e in legacy.items():
        if path in covered:
            continue
        what = e.get("what") or {}
        kind = what.get("kind") or suggest_kind(name=what.get("name") or "", path=path)
        if suppressed(path, e) or is_suppressed(project_root, location=f"category:{kind}", kind=kind):
            continue
        result.append(
            {
                "id": path,
                "name": what.get("name") or Path(path).name,
                "action": "I’m not sure what to do with it. Review the recorded history to set an action.",
                "path": path,
                "event_id": e["event_id"],
                "legacy": True,
                "kind": kind,
                "why": (e.get("why") or "").strip(),
                "claim": e.get("claim"),
                "agent": (e.get("agent") or {}).get("harness"),
            }
        )
    return sorted(result, key=lambda row: (row.get("kind") or "", row["name"], row["id"]))
