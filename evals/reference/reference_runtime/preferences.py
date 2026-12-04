"""Project modes, preferences and suppressions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal



# Project Trace preferences: one file under `.trace/preferences.json`.

Mode = Literal["default", "record_only"]
PREFS_REL = Path(".uncamp") / "preferences.json"
LEGACY_MODE_REL = Path(".uncamp") / "project-mode.json"
LEGACY_SUPPRESS_REL = Path(".uncamp") / "suppressed-items.json"
# Accept legacy discovery|full on read/write; always persist canonical names.
VALID_MODES = frozenset({"default", "record_only", "discovery", "full"})
SCHEMA_VERSION = 1


def preferences_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / PREFS_REL


def normalize_mode(raw: Any) -> Mode:
    """Map legacy Discovery/Full onto record_only/default."""
    text = str(raw or "").strip().lower()
    if text in {"record_only", "discovery"}:
        return "record_only"
    if text in {"default", "full"}:
        return "default"
    # Missing/unknown → default (explicit user approval, exact current identity,
    # and generic safety checks gate retirement).
    return "default"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _normalize_suppressed(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        location = str(row.get("location") or "").strip()
        if not location:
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


def _normalize_agents(raw: Any) -> list[str] | None:
    if not isinstance(raw, list):
        return None
    seen: list[str] = []
    for item in raw:
        val = str(item or "").strip().lower()
        if val and val not in seen:
            seen.append(val)
    return seen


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
        }
        agents = _normalize_agents(data.get("agents"))
        if agents is not None:
            prefs["agents"] = agents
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
    agents: list[str] | None = None,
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
    next_agents = _normalize_agents(agents) if agents is not None else _normalize_agents(current.get("agents"))
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _utc_now(),
        "mode": next_mode,
        "configured": next_configured,
        "suppressed_items": [{k: v for k, v in row.items() if v} for row in next_items],
    }
    if next_agents is not None:
        payload["agents"] = next_agents
    path = _atomic_write(preferences_path(root), payload)
    return path


def read_mode(project_root: Path | str) -> Mode:
    return normalize_mode(load_preferences(project_root)["mode"])


def host_enabled(project_root: Path | str, host: str) -> bool:
    """Check a project's configured agent hosts; missing legacy settings allow all hosts."""
    agents = load_preferences(project_root).get("agents")
    if agents is None:
        return True
    return str(host or "").strip().lower() in agents


def write_mode(project_root: Path | str, mode: str) -> Path:
    return write_preferences(project_root, mode=mode)


def load_suppressions(project_root: Path | str) -> list[dict[str, Any]]:
    return list(load_preferences(project_root)["suppressed_items"])


def write_suppressions(project_root: Path | str, items: list[dict[str, Any]]) -> Path:
    return write_preferences(project_root, suppressed_items=items)


# Per-project Trace mode: default (explicit approval required) vs record_only.
# Agents finish their own workloads in either mode.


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


# Per-item suppressions: app writes; skills skip all action on matching targets.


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


def is_suppressed(
    project_root: Path | str | None,
    *,
    location: str | None = None,
    what_id: str | None = None,
) -> bool:
    """True when a resource identity or exact/enclosing location is suppressed."""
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
            row_id = row.get("what_id")
            if row_id:
                if wid == row_id:
                    return True
                continue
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
