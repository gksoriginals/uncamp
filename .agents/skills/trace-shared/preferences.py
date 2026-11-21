"""Project Trace preferences: one file under `.trace/preferences.json`.

Holds Discovery|Full mode and suppressed items. App writes; skills read.
Migrates legacy `project-mode.json` + `suppressed-items.json` on first read.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

Mode = Literal["discovery", "full"]
PREFS_REL = Path(".trace") / "preferences.json"
LEGACY_MODE_REL = Path(".trace") / "project-mode.json"
LEGACY_SUPPRESS_REL = Path(".trace") / "suppressed-items.json"
VALID_MODES = frozenset({"discovery", "full"})
SCHEMA_VERSION = 1


def preferences_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / PREFS_REL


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
        return "discovery"
    mode = data.get("mode")
    return mode if mode in VALID_MODES else "discovery"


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
        mode = data.get("mode") if data.get("mode") in VALID_MODES else "discovery"
        return {
            "schema_version": SCHEMA_VERSION,
            "updated_at": str(data.get("updated_at") or ""),
            "mode": mode,
            "configured": bool(data.get("configured", True)),
            "suppressed_items": _normalize_suppressed(data.get("suppressed_items")),
        }

    mode = _legacy_mode(root)
    suppressed = _legacy_suppressed(root)
    prefs = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _utc_now(),
        "mode": mode,
        "configured": True,
        "suppressed_items": suppressed,
    }
    if migrate and ((root / LEGACY_MODE_REL).is_file() or (root / LEGACY_SUPPRESS_REL).is_file() or mode != "discovery" or suppressed):
        try:
            write_preferences(root, mode=mode, suppressed_items=suppressed)
        except OSError:
            pass
    return prefs


def write_preferences(
    project_root: Path | str,
    *,
    mode: Mode | None = None,
    suppressed_items: list[dict[str, Any]] | None = None,
    configured: bool | None = None,
) -> Path:
    root = Path(project_root).expanduser()
    current = load_preferences(root, migrate=False)
    previous_mode: Mode = current["mode"]  # type: ignore[assignment]
    next_mode: Mode = mode if mode in VALID_MODES else current["mode"]  # type: ignore[assignment]
    if mode is not None and mode not in VALID_MODES:
        raise ValueError(f"mode must be discovery|full, got {mode!r}")
    if mode is not None:
        next_mode = mode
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
        "suppressed_items": [
            {k: v for k, v in row.items() if v}
            for row in next_items
        ],
    }
    path = _atomic_write(preferences_path(root), payload)
    # Discovery → Full: wake skills to reconcile Item / Actions (not Trash consent).
    if previous_mode == "discovery" and next_mode == "full":
        from .reconcile_hint import request_reconcile

        request_reconcile(root, from_mode="discovery", to_mode="full", reason="mode-changed")
    return path


def read_mode(project_root: Path | str) -> Mode:
    return load_preferences(project_root)["mode"]  # type: ignore[return-value]


def write_mode(project_root: Path | str, mode: Mode) -> Path:
    return write_preferences(project_root, mode=mode)


def load_suppressions(project_root: Path | str) -> list[dict[str, Any]]:
    return list(load_preferences(project_root)["suppressed_items"])


def write_suppressions(project_root: Path | str, items: list[dict[str, Any]]) -> Path:
    return write_preferences(project_root, suppressed_items=items)
