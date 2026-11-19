"""Discovery→Full reconcile hint (not Trash consent).

File: `<project>/.trace/reconcile-hint.json`

Written when mode flips discovery → full. Skills peek/consume it on the next
Trace-aware turn, re-read Item / Actions, and follow instructions that already
authorize action — asking again when consent is missing. Never auto-Trash from
the mode flip alone.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io import atomic_write_text

HINT_REL = Path(".trace") / "reconcile-hint.json"


def reconcile_hint_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / HINT_REL


def _utc_now() -> str:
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
        "requested_at": _utc_now(),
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
        "consumed_at": _utc_now(),
        "consumed_by": agent,
        "summary": summary,
    }
    atomic_write_text(path, json.dumps({k: v for k, v in payload.items() if v is not None}, indent=2) + "\n")
    return prior if prior else payload
