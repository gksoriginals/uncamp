"""Standing exact-path approvals on item_instruction events (ADR-0059 live gap)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .consent import normalize_approval, standing_approvals
from .items import current_items
from .memory import read_events


def approvals_from_event(event: dict[str, Any] | None) -> list[dict[str, str]]:
    if not isinstance(event, dict):
        return []
    raw = event.get("approvals")
    if raw is None and isinstance(event.get("what"), dict):
        raw = event["what"].get("approvals")
    return standing_approvals(raw if isinstance(raw, list) else [])


def load_project_approvals(project_root: Path | str) -> list[dict[str, str]]:
    """Union of standing approvals from every current item_instruction."""
    root = Path(project_root).expanduser().resolve()
    source = root / ".trace" / "memory"
    if not source.exists():
        source = root / ".trace" / "memory.jsonl"
    if not source.exists():
        return []
    events = read_events(source)
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for event in events:
        if event.get("event_type") != "item_instruction":
            continue
        if event.get("status", "active") != "active":
            continue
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
