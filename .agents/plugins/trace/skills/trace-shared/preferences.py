"""Project modes, preferences, suppressions and reconciliation hints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from .core import atomic_write_text
from .find_signals import is_kind_location, kind_id_from_location, kind_location


# Project Trace preferences: one file under `.trace/preferences.json`.

Mode = Literal["default", "record_only"]
PREFS_REL = Path(".trace") / "preferences.json"
LEGACY_MODE_REL = Path(".trace") / "project-mode.json"
LEGACY_SUPPRESS_REL = Path(".trace") / "suppressed-items.json"
# Accept legacy discovery|full on read/write; always persist canonical names.
VALID_MODES = frozenset({"default", "record_only", "discovery", "full"})
CANONICAL_MODES = frozenset({"default", "record_only"})
SCHEMA_VERSION = 1


def preferences_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / PREFS_REL


def normalize_mode(raw: Any) -> Mode:
    """Map legacy Discovery/Full onto record_only/default (ADR-0059)."""
    text = str(raw or "").strip().lower()
    if text in {"record_only", "discovery"}:
        return "record_only"
    if text in {"default", "full"}:
        return "default"
    # Missing/unknown → default (consent still gates removal).
    return "default"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _normalize_keep_kinds(rows: Any) -> list[str]:
    if not isinstance(rows, list):
        return []
    kinds: list[str] = []
    for row in rows:
        text = str(row or "").strip().lower()
        if text and text not in kinds:
            kinds.append(text)
    return kinds


def _normalize_suppressed(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        location = str(row.get("location") or "").strip()
        if not location or location.startswith("coalesce:"):
            continue
        out.append(
            {
                "what_id": str(row.get("what_id") or "").strip() or None,
                "location": location,
                "name": str(row.get("name") or "").strip() or None,
                "suppressed_at": str(row.get("suppressed_at") or "").strip() or None,
            }
        )
    return out


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _legacy_mode(project_root: Path) -> Mode:
    data = _read_json(project_root / LEGACY_MODE_REL)
    if not data:
        return "default"
    return normalize_mode(data.get("mode"))


def _legacy_suppressed(project_root: Path) -> list[dict[str, Any]]:
    data = _read_json(project_root / LEGACY_SUPPRESS_REL)
    if not data:
        return []
    return _normalize_suppressed(data.get("items") or data.get("suppressed_items"))


def load_preferences(project_root: Path | str, *, migrate: bool = True) -> dict[str, Any]:
    root = Path(project_root).expanduser()
    path = preferences_path(root)
    data = _read_json(path)
    if data is not None:
        raw_mode = data.get("mode")
        mode = normalize_mode(raw_mode)
        prefs = {
            "schema_version": SCHEMA_VERSION,
            "updated_at": str(data.get("updated_at") or ""),
            "mode": mode,
            "configured": bool(data.get("configured", True)),
            "suppressed_items": _normalize_suppressed(data.get("suppressed_items")),
            "keep_workload_kinds": _normalize_keep_kinds(data.get("keep_workload_kinds")),
        }
        # Rewrite legacy discovery|full names when migrating.
        if migrate and raw_mode in {"discovery", "full"} and raw_mode != mode:
            try:
                write_preferences(root, mode=mode, suppressed_items=prefs["suppressed_items"])
            except OSError:
                pass
        return prefs

    mode = _legacy_mode(root)
    suppressed = _legacy_suppressed(root)
    prefs = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _utc_now(),
        "mode": mode,
        "configured": True,
        "suppressed_items": suppressed,
        "keep_workload_kinds": [],
    }
    if migrate and (
        (root / LEGACY_MODE_REL).is_file()
        or (root / LEGACY_SUPPRESS_REL).is_file()
        or mode != "default"
        or suppressed
    ):
        try:
            write_preferences(root, mode=mode, suppressed_items=suppressed)
        except OSError:
            pass
    return prefs


def write_preferences(
    project_root: Path | str,
    *,
    mode: str | None = None,
    suppressed_items: list[dict[str, Any]] | None = None,
    configured: bool | None = None,
    keep_workload_kinds: list[str] | None = None,
) -> Path:
    root = Path(project_root).expanduser()
    current = load_preferences(root, migrate=False)
    previous_mode: Mode = normalize_mode(current["mode"])
    if mode is not None and mode not in VALID_MODES:
        raise ValueError(f"mode must be default|record_only (or legacy discovery|full), got {mode!r}")
    next_mode: Mode = normalize_mode(mode) if mode is not None else previous_mode
    next_items = (
        _normalize_suppressed(suppressed_items)
        if suppressed_items is not None
        else current["suppressed_items"]
    )
    next_configured = current.get("configured", True) if configured is None else bool(configured)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _utc_now(),
        "mode": next_mode,
        "configured": next_configured,
        "suppressed_items": [{k: v for k, v in row.items() if v} for row in next_items],
        "keep_workload_kinds": (
            _normalize_keep_kinds(keep_workload_kinds)
            if keep_workload_kinds is not None
            else list(current.get("keep_workload_kinds") or [])
        ),
    }
    path = _atomic_write(preferences_path(root), payload)
    # record_only → default: wake skills to reconcile Item / Actions (not Trash consent).
    if previous_mode == "record_only" and next_mode == "default":

        request_reconcile(root, from_mode="record_only", to_mode="default", reason="mode-changed")
    return path


def read_mode(project_root: Path | str) -> Mode:
    return normalize_mode(load_preferences(project_root)["mode"])


def write_mode(project_root: Path | str, mode: str) -> Path:
    return write_preferences(project_root, mode=mode)


def load_suppressions(project_root: Path | str) -> list[dict[str, Any]]:
    return list(load_preferences(project_root)["suppressed_items"])


def write_suppressions(project_root: Path | str, items: list[dict[str, Any]]) -> Path:
    return write_preferences(project_root, suppressed_items=items)


# Per-project Trace mode: default (clean up with consent) vs record_only.

MODE_REL = LEGACY_MODE_REL
VALID = CANONICAL_MODES


def mode_path(project_root: Path | str) -> Path:
    """Legacy path; preferences.json is authoritative after migrate."""
    return Path(project_root).expanduser() / MODE_REL


def find_project_root(start: Path | str) -> Path | None:
    """Walk up for a *project* Trace folder — not the global `~/.trace` index home."""
    from .project_root import is_project_trace_dir

    cur = Path(start).expanduser().resolve()
    if cur.is_file():
        cur = cur.parent
    for _ in range(64):
        if is_project_trace_dir(cur):
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def allows_cleanup(project_root: Path | str) -> bool:
    """False in record_only: no destructive action on project-work resources."""
    return read_mode(project_root) == "default"


def refuse_trash_if_record_only(start: Path | str) -> None:
    """Raise when the enclosing project is record_only."""
    root = find_project_root(start)
    if root is None:
        return
    if not allows_cleanup(root):
        raise ValueError("record-only: project mode forbids Trash; record Item/Actions only")


# Back-compat alias (pre-ADR-0059 name).
refuse_trash_if_discovery = refuse_trash_if_record_only


# Per-item suppressions: app writes; skills skip all action on matching targets.

SUPPRESS_REL = LEGACY_SUPPRESS_REL


def suppressions_path(project_root: Path | str) -> Path:
    """Legacy path; preferences.json is authoritative after migrate."""
    return Path(project_root).expanduser() / SUPPRESS_REL


def _write(project_root: Path | str, items: list[dict[str, Any]]) -> Path:
    return write_suppressions(project_root, items)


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


# Discovery→Full reconcile hint (not Trash consent).

HINT_REL = Path(".trace") / "reconcile-hint.json"


def reconcile_hint_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / HINT_REL


def _reconcile_time() -> str:
    return datetime.now(timezone.utc).isoformat()


def request_reconcile(
    project_root: Path | str,
    *,
    from_mode: str = "discovery",
    to_mode: str = "full",
    reason: str = "mode-changed",
) -> Path:
    """Create or refresh a pending reconcile hint."""
    path = reconcile_hint_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "status": "pending",
        "reason": reason,
        "from_mode": from_mode,
        "to_mode": to_mode,
        "requested_at": _reconcile_time(),
        "note": (
            "Mode flip allows cleanup under Full rules; it is not Trash consent. "
            "Re-read Item / Actions, recheck identity, follow clear approvals, ask otherwise."
        ),
    }
    atomic_write_text(path, json.dumps(payload, indent=2) + "\n")
    return path


def peek_reconcile(project_root: Path | str) -> dict[str, Any] | None:
    path = reconcile_hint_path(project_root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("status") != "pending":
        return None
    return data


def consume_reconcile(
    project_root: Path | str,
    *,
    agent: str | None = None,
    summary: str | None = None,
) -> dict[str, Any] | None:
    """Mark the pending hint consumed (or no-op if absent). Returns prior payload."""
    path = reconcile_hint_path(project_root)
    pending = peek_reconcile(project_root)
    if pending is None and not path.is_file():
        return None
    prior: dict[str, Any]
    if path.is_file():
        try:
            prior = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(prior, dict):
                prior = pending or {}
        except (OSError, json.JSONDecodeError):
            prior = pending or {}
    else:
        prior = pending or {}
    payload = {
        **prior,
        "schema_version": 1,
        "status": "consumed",
        "consumed_at": _reconcile_time(),
        "consumed_by": agent,
        "summary": summary,
    }
    atomic_write_text(path, json.dumps({k: v for k, v in payload.items() if v is not None}, indent=2) + "\n")
    return prior if prior else payload
