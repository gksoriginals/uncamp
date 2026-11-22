"""Per-item suppressions: app writes; skills skip all action on matching targets.

Canonical store: `.trace/preferences.json` → `suppressed_items`
(legacy `.trace/suppressed-items.json` migrated on read).

Minus on Home means full suppress — hide from Item / Actions and do not investigate,
revise, propose, or Trash until the user restores the entry.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import preferences as prefs
from .categories import is_kind_location, kind_id_from_location, kind_location
from .project_mode import find_project_root

SUPPRESS_REL = prefs.LEGACY_SUPPRESS_REL
SCHEMA_VERSION = prefs.SCHEMA_VERSION


def suppressions_path(project_root: Path | str) -> Path:
    """Legacy path; preferences.json is authoritative after migrate."""
    return Path(project_root).expanduser() / SUPPRESS_REL


def load_suppressions(project_root: Path | str) -> list[dict[str, Any]]:
    return prefs.load_suppressions(project_root)


def _write(project_root: Path | str, items: list[dict[str, Any]]) -> Path:
    return prefs.write_suppressions(project_root, items)


def suppress(
    project_root: Path | str,
    *,
    location: str,
    what_id: str | None = None,
    name: str | None = None,
) -> Path:
    location = location.strip()
    if not location:
        raise ValueError("location required")
    if location.startswith("coalesce:"):
        raise ValueError("coalesce display ids are not suppress keys; use category:<kind> or a path")
    items = load_suppressions(project_root)
    for row in items:
        if row["location"] == location and row.get("what_id") == what_id:
            if name:
                row["name"] = name
            return _write(project_root, items)
    items.append(
        {
            "what_id": what_id,
            "location": location,
            "name": name,
            "suppressed_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return _write(project_root, items)


def unsuppress(project_root: Path | str, *, location: str | None = None, what_id: str | None = None) -> Path:
    if location is None and what_id is None:
        raise ValueError("location or what_id required")
    items = load_suppressions(project_root)
    kept: list[dict[str, Any]] = []
    for row in items:
        match = what_id is not None and row.get("what_id") == what_id
        if what_id is None:
            match = location is not None and row["location"] == location
        if match:
            continue
        kept.append(row)
    return _write(project_root, kept)


def _kind_from_path_or_meta(location: str, *, kind: str | None = None, name: str = "") -> str | None:
    """Match a suppression only to a recorded kind or a ``category:`` location.

    Name and path text do not select a kind (ADR-0072).
    """
    del name
    if is_kind_location(location):
        return kind_id_from_location(location)
    if kind and kind.strip():
        return kind.strip()
    return None


def is_suppressed(
    project_root: Path | str | None,
    *,
    location: str | None = None,
    what_id: str | None = None,
    kind: str | None = None,
    name: str = "",
) -> bool:
    """True when location/what_id matches a suppression, including kind inheritance."""
    if project_root is None:
        return False
    rows = load_suppressions(project_root)
    if not rows:
        return False
    loc = (location or "").strip()
    wid = (what_id or "").strip() or None
    for row in rows:
        if wid and row.get("what_id") and row["what_id"] == wid:
            return True
        if not loc:
            continue
        if row["location"] == loc:
            if is_kind_location(loc):
                return True
            row_id = row.get("what_id")
            if row_id:
                if wid == row_id:
                    return True
                continue
            return True
        suppressed_kind = kind_id_from_location(row["location"])
        if suppressed_kind:
            target_kind = _kind_from_path_or_meta(loc, kind=kind, name=name)
            if target_kind == suppressed_kind:
                return True
            if is_kind_location(loc) and kind_id_from_location(loc) == suppressed_kind:
                return True
        if not row.get("what_id") and loc.startswith("/") and row["location"].startswith("/"):
            suppressed = row["location"].rstrip("/")
            if loc == suppressed or loc.startswith(suppressed + "/"):
                return True
    return False


def refuse_trash_if_suppressed(start: Path | str, *, relative_path: str | None = None) -> None:
    """Raise ValueError when the path (or enclosing project target) is suppressed."""
    root = find_project_root(start)
    if root is None:
        return
    candidate = Path(start).expanduser()
    if relative_path:
        candidate = (Path(start).expanduser() / relative_path).resolve()
    else:
        candidate = candidate.resolve() if candidate.exists() else candidate
    location = str(candidate)
    if is_suppressed(root, location=location):
        raise ValueError("suppressed: item is ignored; restore from Ignored items before acting")


def suppress_key_for_item(
    *,
    location: str,
    what_id: str | None = None,
    member_paths: list[str] | None = None,
    is_kind_scoped: bool = False,
    category_id: str | None = None,
) -> list[dict[str, str]]:
    """Expand a Home row into durable suppress entries (never coalesce: ids)."""
    loc = location.strip()
    if loc.startswith("coalesce:") and category_id:
        loc = kind_location(category_id)
    keys: list[dict[str, str]] = []
    if is_kind_location(loc) or is_kind_scoped:
        kind = kind_id_from_location(loc) or category_id
        if kind:
            entry: dict[str, str] = {"location": kind_location(kind)}
            if what_id:
                entry["what_id"] = what_id
            keys.append(entry)
            return keys
    if member_paths and len(member_paths) > 1:
        for path in member_paths:
            keys.append({"location": path, **({"what_id": what_id} if what_id else {})})
        return keys
    if loc:
        entry = {"location": loc}
        if what_id:
            entry["what_id"] = what_id
        keys.append(entry)
    return keys
