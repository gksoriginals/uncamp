"""Standing exact-path approvals on current item_instruction revisions (ADR-0059)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .consent import normalize_approval, standing_approvals
from .items import current_items
from .memory import default_memory_dir, default_memory_log, read_events


def approvals_from_event(event: dict[str, Any] | None) -> list[dict[str, str]]:
    if not isinstance(event, dict):
        return []
    raw = event.get("approvals")
    if raw is None and isinstance(event.get("what"), dict):
        raw = event["what"].get("approvals")
    return standing_approvals(raw if isinstance(raw, list) else [])


def _memory_source(root: Path) -> Path | None:
    mem = default_memory_dir(root)
    if mem.exists():
        return mem
    log = default_memory_log(root)
    return log if log.exists() else None


def load_project_approvals(project_root: Path | str) -> list[dict[str, str]]:
    """Union of standing approvals from *current* item_instruction revisions only.

    Superseded revisions (correction_of chains / replaced same-path heads) must
    not keep a revoked exact approval alive for consent_check.
    """
    root = Path(project_root).expanduser().resolve()
    source = _memory_source(root)
    if source is None:
        return []
    events = read_events(source)
    by_id = {e.get("event_id"): e for e in events if e.get("event_id")}
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for row in current_items(events, project_root=root):
        event = by_id.get(row.get("event_id"))
        for approval in approvals_from_event(event):
            key = (approval["path"], approval["fingerprint"])
            if key in seen:
                continue
            seen.add(key)
            out.append(approval)
    return out


def validate_approvals_field(value: Any) -> list[dict[str, Any]]:
    """Normalize optional item_instruction.approvals for schema/recorder."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("approvals must be a list")
    out: list[dict[str, Any]] = []
    for entry in value:
        normalized = normalize_approval(entry)
        if normalized is None:
            continue
        row = dict(normalized)
        if isinstance(entry, dict):
            for key in ("scope", "granted_at", "source"):
                if entry.get(key) not in (None, ""):
                    row[key] = entry[key]
        out.append(row)
    return out
