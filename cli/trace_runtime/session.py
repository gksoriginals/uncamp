"""Session records, host identity, usage readers and health thresholds."""

from __future__ import annotations

import hashlib
import json
import os
import re
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import (
    MIN_HEALTH_WINDOW_SECONDS,
    SchemaError,
    atomic_write_bytes,
    atomic_write_text,
    exclusive_lock,
    metric_off,
)


# Session, baseline, and health-score contract.

SCHEMA_VERSION = 1
RESOURCE_METRICS = (
    ("processes", "workloads", "count"),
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
            return datetime.fromisoformat(text[:-1] + "+00:00")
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
    if cleaned != text and not all(ch.isalnum() or ch in "-_" for ch in text):
        return f"{cleaned[:96]}-{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    if len(text) > 120:
        return f"{cleaned[:96]}-{hashlib.sha256(text.encode()).hexdigest()[:16]}"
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
    """Compare point readings using the shared per-dimension noise floors."""
    before = normalize_metrics(baseline)
    later = normalize_metrics(after)
    rows: list[dict[str, Any]] = []
    off_metrics: list[dict[str, Any]] = []
    for key, dimension, unit in RESOURCE_METRICS:
        start = before[key]
        end = later[key]
        is_off = metric_off(key, start, end)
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
    workload_keys = ("processes",)
    workload_before = sum(before[key] for key in workload_keys)
    workload_after = sum(later[key] for key in workload_keys)
    workload_off = any(metric_off(key, before[key], later[key]) for key in workload_keys)
    health_off = any(metric_off(key, before[key], later[key]) for key in ("memory_bytes", "cpu_percent"))
    disk_off = metric_off("disk_bytes", before["disk_bytes"], later["disk_bytes"])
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
    return {
        "health": {
            "score": score,
            "passed": passed,
            "off_count": off_count,
            "label": "Back to baseline" if passed else f"{off_count} off",
            "metrics": rows,
        },
        "dimensions": dimensions,
        "tokens": token_report(tokens),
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
        "session_id": session_id,
        "project_id": project_id,
        "project_root": project_root,
        "agent": agent or "unknown",
        "started_at": stamp,
        "ended_at": None,
        "baseline": {"captured_at": stamp, "metrics": normalize_metrics(metrics)},
        "after": None,
        "health": None,
        "tokens": token_report(None, reason="Session has not ended"),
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
    if document.get("late_close_reason"):
        document["close_reason"] = document["late_close_reason"]
    document["after"] = {"captured_at": stamp, "metrics": normalize_metrics(metrics)}
    health = scored["health"]
    start, end = parse_stamp(document.get("started_at")), parse_stamp(stamp)
    reason = None
    if document.get("late_open"):
        reason = "The session baseline was captured after work could have started"
    elif document.get("deferred_project_baseline"):
        reason = "Project storage measurements began after the session started"
    elif start is None or end is None or (end - start).total_seconds() < MIN_HEALTH_WINDOW_SECONDS:
        reason = f"The measured window was shorter than {MIN_HEALTH_WINDOW_SECONDS} seconds or unavailable"
    elif document.get("late_close"):
        reason = document["late_close_reason"]
    elif document.get("late_cache_paths"):
        reason = "Some cache measurements began after the session baseline"
    elif scored["outside_project"].get("lower_bound"):
        reason = "Some storage measurements are incomplete"
    elif not document.get("process_baseline_available", document.get("process_baseline") is not None):
        reason = "The session-start process baseline was unavailable"
    health["reliability"] = "partial" if reason else "reliable"
    if reason:
        health.update(score=None, passed=False, label="Partial baseline", reason=reason)
    if scored["outside_project"].get("lower_bound"):
        scored["dimensions"]["storage"].update(reliability="partial", reason="Some storage measurements are incomplete")
    document["health"] = health
    document["dimensions"] = scored["dimensions"]
    document["tokens"] = scored["tokens"]
    document["outside_project"] = scored["outside_project"]
    document["stopped"] = list(stopped or [])
    document["kept"] = list(kept or [])
    document["candidates"] = list(candidates or [])
    return document


def write_session(project_root: Path | str, document: dict[str, Any]) -> Path:
    document = dict(document)
    bulky = ("process_baseline", "footprint_mark", "cache_paths", "reported_cache_paths", "tmp_dirs",
             "candidates", "stop_phase",
             "late_cache_paths")
    sidecar = read_baseline(project_root, document)
    moved = {key: document.pop(key) for key in bulky if key in document}
    if moved:
        sidecar.setdefault("session_fields", {}).update(moved)
        write_baseline(project_root, document["session_id"], sidecar)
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
    sidecar = read_baseline(Path(project_root), data)
    data.update(sidecar.get("session_fields") or {})
    return data


# Host identity contract.
#
# Accept session, conversation, then thread IDs, in snake_case/camelCase or
# as {session|conversation|thread: {id: ...}}. An explicit host value wins
# against a CLI alias. A headless process uses its host environment or a
# local ID derived from its process-session identity. No project-wide active
# session is inferred, since multiple coding sessions can share a checkout.

ID_FIELDS = ("session", "conversation", "thread")
ENV_FIELDS = ("CODEX_THREAD_ID", "CURSOR_SESSION_ID", "CLAUDE_SESSION_ID", "TRACE_SESSION_ID")


def _id(value) -> str:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value and len(value) <= 512 and not any(ord(char) < 32 for char in value):
            return value
    return ""


def payload_ids(payload: dict) -> list[str]:
    keys = {re.sub(r"[_-]", "", key).lower(): value for key, value in payload.items()}
    values = []
    for field in ID_FIELDS:
        nested = keys.get(field)
        value = _id(keys.get(field + "id")) or (_id(nested.get("id")) if isinstance(nested, dict) else "")
        if value and value not in values:
            values.append(value)
    return values


def env_id() -> str:
    return next((value for key in ENV_FIELDS if (value := _id(os.environ.get(key)))), "")


def _identity(row) -> dict:
    return {"pid": row.pid, "pgid": row.pgid, "started_at": row.started_at, "birth": row.birth}


def process_context(rows) -> tuple[dict | None, str]:
    """Identify the nearest enclosing process-group leader by kernel facts."""
    by_pid = {row.pid: row for row in rows}
    row = by_pid.get(os.getpid())
    try:
        session_pid = os.getsid(0)
    except OSError:
        session_pid = 0
    lineage = set()
    anchor = None
    while row and row.pid > 1 and row.pid not in lineage:
        lineage.add(row.pid)
        if row.pid != os.getpid() and row.pid == row.pgid and anchor is None:
            anchor = _identity(row)
        row = by_pid.get(row.ppid)
    session = by_pid.get(session_pid)
    scope = anchor or (_identity(session) if session else None)
    evidence = (scope["pid"], scope["started_at"], scope["pgid"]) if scope else (os.getppid(), os.getpgrp())
    key = "local-" + hashlib.sha256(repr(evidence).encode()).hexdigest()[:24]
    if anchor:
        anchor_row = by_pid.get(anchor["pid"])
        parent = by_pid.get(anchor_row.ppid) if anchor_row else None
        anchor = {**anchor, "parent": _identity(parent) if parent and parent.pid > 1 else None}
    return anchor, key


def _binding_path(root: Path, key: str) -> Path:
    return root / ".trace" / "sessions" / ".bindings" / f"{key}.json"


def _binding(path: Path) -> list[str]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result if isinstance(result, list) else []
    except (OSError, ValueError):
        return []


def bind_host(root: Path, key: str, host: str) -> None:
    path = _binding_path(root, key)
    with exclusive_lock(path):
        previous = _binding(path)
        if host not in previous:
            atomic_write_text(path, json.dumps([*previous, host]) + "\n")


def cli_identity(root: Path, requested: str | None, rows) -> tuple[str, list[str], dict | None]:
    anchor, key = process_context(rows)
    bound = _binding(_binding_path(root, key))
    explicit = env_id()
    if explicit:
        chosen = explicit
    elif requested in bound or (requested and session_file(root, requested).is_file()):
        chosen = requested
    elif len(bound) == 1 and not session_file(root, key).is_file():
        chosen = bound[0]
    elif requested and workloads_file(root, requested).is_file():
        chosen = requested  # Recover notes written before host identity was recorded.
    else:
        chosen = key
    aliases = [value for value in (requested, key) if value and value != chosen]
    return chosen, aliases, anchor


# Read numeric usage only from explicit host usage fields or a host transcript.

FIELDS = {
    "input": ("input", "input_tokens", "prompt_tokens"),
    "output": ("output", "output_tokens", "completion_tokens"),
    "total": ("total", "total_tokens"),
    "cached": ("cached", "cached_input_tokens", "cached_tokens", "cache_read_tokens", "cache_read_input_tokens"),
    "cache_write": ("cache_write", "cache_creation_input_tokens", "cache_write_tokens", "cache_creation_tokens"),
}
# Providers that report cache reads/writes beside (not inside) input tokens (Claude, Cursor).
_ADDITIVE_CACHE_KEYS = {"cachereadinputtokens", "cachecreationinputtokens", "cachereadtokens", "cachewritetokens"}


def counts(data: dict | None) -> dict:
    result = {}
    source = {key.replace("_", "").lower(): value for key, value in (data or {}).items()}
    for target, keys in FIELDS.items():
        for key in keys:
            value = source.get(key.replace("_", ""))
            if type(value) is int and value >= 0:
                result[target] = value
                break
    if "input" in result and "output" in result:
        additive = bool(_ADDITIVE_CACHE_KEYS & set(source)) or source.get("cacheadditive") is True
        if additive:
            result["cache_additive"] = True
        result.setdefault("total", result["input"] + result["output"] + (
            result.get("cached", 0) + result.get("cache_write", 0) if additive else 0))
    return result


def host_tokens(data: dict | None) -> dict:
    data = data or {}
    if isinstance(data.get("host"), dict):
        data = data["host"]
    usage = counts(data)
    if not usage and type(data.get("session")) is int and data["session"] >= 0:
        usage = {"total": data["session"]}
    if usage:
        return {**usage, "source": data.get("source") or "legacy"}
    return {"status": "unknown", "reason": data.get("reason") or "Host and CLI supplied no token usage"}


def token_report(data: dict | None, *, reason: str | None = None, trace: dict | None = None) -> dict:
    host = host_tokens(data)
    if reason and not data:
        host["reason"] = reason
    prior_trace = (data or {}).get("trace")
    return {"host": host, "trace": trace if trace is not None else (
        prior_trace if isinstance(prior_trace, dict) else trace_estimate([])
    )}


def trace_estimate(samples: list[dict], *, transcript: bool = False) -> dict:
    sizes = [row["stdout_bytes"] + row["stderr_bytes"] for row in samples]
    direct = sum(sizes)
    context = sum(size * row.get("remaining_turns", len(sizes) - index)
                  for index, (size, row) in enumerate(zip(sizes, samples)))
    method = "transcript+cli_bytes/4" if transcript else "cli_bytes/4; remaining calls proxy"
    if any(row.get("mixed_output_excluded") for row in samples):
        method += "; mixed tool output excluded"
    return {"direct_estimate": (direct + 3) // 4, "context_estimate": (context + 3) // 4,
            "method": method,
            "calls": len(samples)}


def baseline_file(project_root: Path | str, session_id: str) -> Path:
    return Path(project_root).expanduser() / ".trace" / "state" / f"{safe_session_id(session_id)}.baseline.z"


def read_baseline(root: Path, document: dict) -> dict:
    path = baseline_file(root, document["session_id"])
    if path.is_file():
        raw = path.read_bytes()
        try:
            return json.loads(zlib.decompress(raw).decode("utf-8"))
        except zlib.error:
            return json.loads(raw.decode("utf-8"))
    # Read pre-state-dir sidecars during upgrade.
    legacy = session_file(root, document["session_id"]).with_suffix(".baseline.json")
    if legacy.is_file():
        return json.loads(legacy.read_text(encoding="utf-8"))
    return {key: document[key] for key in ("process_baseline", "footprint_mark") if key in document}


def write_baseline(root: Path, session_id: str, baseline: dict) -> None:
    path = baseline_file(root, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(baseline, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    atomic_write_bytes(path, zlib.compress(payload, level=9))
