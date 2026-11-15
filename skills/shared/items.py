"""Current item instructions shared by /trace and the app's matching projection."""
from datetime import datetime, timezone
from pathlib import Path


def current_items(events):
    corrected = {e.get("correction_of") for e in events if e.get("correction_of")}
    def order(event):
        try:
            at = datetime.fromisoformat(event.get("created", {}).get("at", "").replace("Z", "+00:00"))
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            at = datetime.min.replace(tzinfo=timezone.utc)
        return at, event.get("event_id", "")
    active = sorted((e for e in events if e.get("event_id") not in corrected
                     and e.get("status", "active") == "active"), key=order)
    instructions, legacy = {}, {}
    for e in active:
        what = e.get("what") or {}
        path = what.get("location", "")
        if not path.startswith("/"):
            continue
        if e.get("event_type") == "item_instruction":
            instructions[what.get("id") or path] = e
        elif e.get("event_type") in {"artifact", "setup_change", "decision", "cleanup_proposal", "cleanup_outcome"}:
            if (e.get("cleanup") or {}).get("outcome") != "nothing_to_clean":
                legacy[path] = e
    covered = {e["what"]["location"] for e in instructions.values()}
    result = [{"id": e["what"]["id"], "name": e["what"].get("name") or "Item",
               "action": e.get("action") or "I’m not sure what to do with it.",
               "path": e["what"]["location"], "event_id": e["event_id"], "legacy": False}
              for e in instructions.values()]
    result += [{"id": path, "name": e["what"].get("name") or Path(path).name,
                "action": "I’m not sure what to do with it. Review the recorded history to set an action.",
                "path": path, "event_id": e["event_id"], "legacy": True}
               for path, e in legacy.items() if path not in covered]
    return sorted(result, key=lambda row: (row["name"], row["id"]))
