"""Session, baseline, and health-score contract (ADR-0070).

Python writes `.trace/sessions/<id>.json`. The Swift app reads the same fields.
Token cost is tracked on the session. It does not mark the Mac off baseline:
spending tokens is not a leftover process, port, or byte.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io import atomic_write_text
from .schemas import SchemaError

SCHEMA_VERSION = 1
RESOURCE_METRICS = (
    ("processes", "workloads", "count"),
    ("ports", "workloads", "count"),
    ("containers", "workloads", "count"),
    ("simulators", "workloads", "count"),
    ("memory_bytes", "health", "bytes"),
    ("cpu_percent", "health", "percent"),
    ("disk_bytes", "storage", "bytes"),
)
METRIC_IDS = tuple(row[0] for row in RESOURCE_METRICS)


_PS_LSTART = "%a %b %d %H:%M:%S %Y"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_stamp(value: str) -> datetime | None:
    """Parse an ISO session stamp or a `ps` lstart stamp.

    `ps` lstart is local time. ISO stamps ending in Z are UTC. Tokens that
    are not timestamps, such as the contract tests' ``t0``, return None so
    the caller can keep lexicographic order.
    """
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z") and "T" in text:
        try:
            return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    if "T" in text:
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
    try:
        naive = datetime.strptime(text, _PS_LSTART)
    except ValueError:
        return None
    return naive.astimezone()


def safe_session_id(session_id: str) -> str:
    text = str(session_id or "").strip()
    if not text:
        raise SchemaError("session_id is required")
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text)[:120]
    if not cleaned:
        raise SchemaError("session_id is required")
    return cleaned


def session_file(project_root: Path | str, session_id: str) -> Path:
    root = Path(project_root).expanduser()
    return root / ".trace" / "sessions" / f"{safe_session_id(session_id)}.json"


def workloads_file(project_root: Path | str, session_id: str) -> Path:
    root = Path(project_root).expanduser()
    return root / ".trace" / "sessions" / f"{safe_session_id(session_id)}.workloads.json"


def empty_metrics() -> dict[str, int]:
    return {key: 0 for key in (*METRIC_IDS, "tokens")}


def _number(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(f"{label} must be a number")
    return int(value)


def normalize_metrics(raw: Any, *, label: str = "metrics") -> dict[str, int]:
    data = raw if isinstance(raw, dict) else {}
    metrics = empty_metrics()
    for key in metrics:
        if key in data and data[key] is not None:
            metrics[key] = _number(data[key], f"{label}.{key}")
    return metrics


def score_session(
    baseline: dict[str, Any],
    after: dict[str, Any],
    *,
    setup_before: int = 0,
    setup_after: int = 0,
    tokens: dict[str, Any] | None = None,
    outside: dict[str, Any] | None = None,
    leftover_detail: str = "",
) -> dict[str, Any]:
    """Compare cheap point readings. A metric is off when the end value is higher."""
    before = normalize_metrics(baseline)
    later = normalize_metrics(after)
    rows: list[dict[str, Any]] = []
    off_metrics: list[dict[str, Any]] = []
    for key, dimension, unit in RESOURCE_METRICS:
        start = before[key]
        end = later[key]
        is_off = end > start
        row = {
            "id": key,
            "dimension": dimension,
            "before": start,
            "after": end,
            "unit": unit,
            "off": is_off,
            "detail": leftover_detail if is_off else "",
        }
        rows.append(row)
        if is_off:
            off_metrics.append(row)
    off_count = len(off_metrics)
    total = len(RESOURCE_METRICS)
    score = int(round(100 * (total - off_count) / total)) if total else 100
    passed = off_count == 0
    workload_keys = ("processes", "ports", "containers", "simulators")
    workload_before = sum(before[key] for key in workload_keys)
    workload_after = sum(later[key] for key in workload_keys)
    workload_off = any(later[key] > before[key] for key in workload_keys)
    health_off = later["memory_bytes"] > before["memory_bytes"] or later["cpu_percent"] > before["cpu_percent"]
    disk_off = later["disk_bytes"] > before["disk_bytes"]
    setup_off = int(setup_after) > 0
    dimensions = {
        "storage": {
            "before": before["disk_bytes"],
            "after": later["disk_bytes"],
            "unit": "bytes",
            "off": disk_off,
            "detail": leftover_detail if disk_off else "",
        },
        "workloads": {
            "before": workload_before,
            "after": workload_after,
            "unit": "count",
            "off": workload_off,
            "detail": leftover_detail if workload_off else "",
        },
        "setup": {
            "before": int(setup_before),
            "after": int(setup_after),
            "unit": "count",
            "off": setup_off,
            "detail": "Setup cues still queued" if setup_off else "",
        },
        "health": {
            "before": before["memory_bytes"],
            "after": later["memory_bytes"],
            "unit": "bytes",
            "off": health_off,
            "detail": leftover_detail if health_off else "",
        },
    }
    token_report = {
        "trace": None if not tokens else tokens.get("trace"),
        "session": None if not tokens else tokens.get("session"),
    }
    return {
        "health": {
            "score": score,
            "passed": passed,
            "off_count": off_count,
            "label": "Back to baseline" if passed else f"{off_count} off",
            "metrics": rows,
        },
        "dimensions": dimensions,
        "tokens": token_report,
        "outside_project": outside
        or {"bytes": None, "lower_bound": False, "parts": []},
    }


def new_session(
    *,
    session_id: str,
    project_id: str,
    project_root: str,
    agent: str,
    metrics: dict[str, Any] | None = None,
    captured_at: str | None = None,
    outside: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = captured_at or utc_now()
    return {
        "schema_version": SCHEMA_VERSION,
        "session_id": safe_session_id(session_id),
        "project_id": project_id,
        "project_root": project_root,
        "agent": agent or "unknown",
        "started_at": stamp,
        "ended_at": None,
        "baseline": {"captured_at": stamp, "metrics": normalize_metrics(metrics)},
        "after": None,
        "health": None,
        "tokens": {"trace": None, "session": None},
        "outside_project": outside or {"bytes": None, "lower_bound": False, "parts": []},
        "dimensions": None,
        "stopped": [],
        "kept": [],
        "candidates": [],
    }


def close_record(
    document: dict[str, Any],
    *,
    metrics: dict[str, Any],
    captured_at: str | None = None,
    setup_before: int = 0,
    setup_after: int = 0,
    tokens: dict[str, Any] | None = None,
    outside: dict[str, Any] | None = None,
    stopped: list[dict[str, Any]] | None = None,
    kept: list[dict[str, Any]] | None = None,
    candidates: list[dict[str, Any]] | None = None,
    leftover_detail: str = "",
) -> dict[str, Any]:
    stamp = captured_at or utc_now()
    baseline = (document.get("baseline") or {}).get("metrics") or {}
    scored = score_session(
        baseline,
        metrics,
        setup_before=setup_before,
        setup_after=setup_after,
        tokens=tokens,
        outside=outside if outside is not None else document.get("outside_project"),
        leftover_detail=leftover_detail,
    )
    document = dict(document)
    document["ended_at"] = stamp
    document["after"] = {"captured_at": stamp, "metrics": normalize_metrics(metrics)}
    document["health"] = scored["health"]
    document["dimensions"] = scored["dimensions"]
    document["tokens"] = scored["tokens"]
    document["outside_project"] = scored["outside_project"]
    document["stopped"] = list(stopped or [])
    document["kept"] = list(kept or [])
    document["candidates"] = list(candidates or [])
    return document


def write_session(project_root: Path | str, document: dict[str, Any]) -> Path:
    path = session_file(project_root, document["session_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    return path


def read_session(project_root: Path | str, session_id: str) -> dict[str, Any]:
    path = session_file(project_root, session_id)
    if not path.is_file():
        raise SchemaError(f"no session file at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise SchemaError("session schema_version must be 1")
    return data
