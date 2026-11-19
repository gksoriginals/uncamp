"""Append-only decision reasoning log for review (not shown in the app UI).

File: `<project>/.trace/decision-log.jsonl`

One JSON object per line. Skills append when they set or revise an item action.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io import atomic_write_text
from .redact import redact_text

LOG_REL = Path(".trace") / "decision-log.jsonl"


def decision_log_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / LOG_REL


def append_decision(
    project_root: Path | str,
    *,
    reasoning: str,
    action: str | None = None,
    what_id: str | None = None,
    location: str | None = None,
    name: str | None = None,
    event_id: str | None = None,
    agent: str | None = None,
    session_id: str | None = None,
    claim: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Append one reasoning record. Returns the log path."""
    text = redact_text((reasoning or "").strip())
    if not text:
        raise ValueError("reasoning must be a non-empty string")
    path = decision_log_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    row: dict[str, Any] = {
        "at": datetime.now(timezone.utc).isoformat(),
        "reasoning": text,
    }
    if action:
        row["action"] = action
    if what_id:
        row["what_id"] = what_id
    if location:
        row["location"] = location
    if name:
        row["name"] = name
    if event_id:
        row["event_id"] = event_id
    if agent:
        row["agent"] = agent
    if session_id:
        row["session_id"] = session_id
    if claim:
        row["claim"] = claim
    if extra:
        for key, value in extra.items():
            if value is not None and key not in row:
                row[key] = value
    line = json.dumps(row, ensure_ascii=False) + "\n"
    if path.is_file():
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    else:
        atomic_write_text(path, line)
    return path


def read_decisions(project_root: Path | str) -> list[dict[str, Any]]:
    path = decision_log_path(project_root)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("reasoning"):
            rows.append(obj)
    return rows


def decisions_for_item(
    project_root: Path | str,
    *,
    what_id: str | None = None,
    location: str | None = None,
) -> list[dict[str, Any]]:
    rows = read_decisions(project_root)
    out: list[dict[str, Any]] = []
    for row in rows:
        if what_id and row.get("what_id") == what_id:
            out.append(row)
            continue
        if location and row.get("location") == location:
            out.append(row)
    return out
