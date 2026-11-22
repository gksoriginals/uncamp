"""Session records, host identity, usage readers and health thresholds."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import atomic_write_text, exclusive_lock, SchemaError


# Session, baseline, and health-score contract (ADR-0070).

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
    workload_keys = ("processes", "ports", "containers", "simulators")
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
    document["after"] = {"captured_at": stamp, "metrics": normalize_metrics(metrics)}
    health = scored["health"]
    start, end = parse_stamp(document.get("started_at")), parse_stamp(stamp)
    reason = None
    if document.get("late_open"):
        reason = "The session baseline was captured after work could have started"
    elif start is None or end is None or (end - start).total_seconds() < MIN_HEALTH_WINDOW_SECONDS:
        reason = f"The measured window was shorter than {MIN_HEALTH_WINDOW_SECONDS} seconds or unavailable"
    elif document.get("late_cache_paths"):
        reason = "Some cache measurements began after the session baseline"
    elif document.get("process_baseline") is None:
        reason = "The session-start process baseline was unavailable"
    health["reliability"] = "partial" if reason else "reliable"
    if reason:
        health.update(score=None, passed=False, label="Partial baseline", reason=reason)
    document["health"] = health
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


# Host identity contract (ADR-0073).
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
        chosen = requested  # Recover notes written before ADR-0073.
    else:
        chosen = key
    aliases = [value for value in (requested, key) if value and value != chosen]
    return chosen, aliases, anchor


# Read numeric usage only from explicit host usage fields or a host transcript.

FIELDS = {
    "input": ("input", "input_tokens", "prompt_tokens"),
    "output": ("output", "output_tokens", "completion_tokens"),
    "total": ("total", "total_tokens"),
    "trace": ("trace", "trace_tokens"),
    "session": ("session", "session_tokens"),
}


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
        result.setdefault("total", result["input"] + result["output"])
    return result


def token_report(data: dict | None, *, reason: str = "Host and CLI supplied no token usage") -> dict:
    usage = counts(data)
    if not usage:
        return {"status": "unknown", "reason": (data or {}).get("reason") or reason}
    return {"status": "known", **usage}


def usage_fields(row: dict) -> tuple[dict, dict]:
    """Return cumulative and per-response usage without inspecting message text."""
    nodes = [row]
    while nodes:
        node = nodes.pop(0)
        keys = {key.replace("_", "").lower(): value for key, value in node.items()}
        total = keys.get("totaltokenusage") or keys.get("totalusage") or keys.get("cumulativeusage")
        if isinstance(total, dict) and counts(total):
            return counts(total), {}
        direct = counts(node)
        if direct:
            return {}, direct
        for key in ("message", "payload", "response", "info", "usage", "tokenusage", "lasttokenusage", "tokens", "data"):
            value = keys.get(key)
            if isinstance(value, dict):
                nodes.append(value)
    return {}, {}


def host_usage(payload: dict, project: Path) -> dict:
    cumulative, direct = usage_fields(payload)
    if cumulative or direct:
        return cumulative or direct
    path = payload.get("transcript_path") or payload.get("transcriptPath")
    if not isinstance(path, str) or not path:
        return token_report(None, reason="Host hook supplied neither usage nor a transcript")
    transcript = Path(path).expanduser()
    if not transcript.is_absolute():
        transcript = project / transcript
    try:
        # Resolve and validate before opening. Never follow a credential-file alias.
        transcript = transcript.resolve(strict=True)
        if transcript.suffix.lower() not in {".jsonl", ".json", ".ndjson"} or any(
            part.lower() in {"auth.json", "credentials.json", "keychain", "keychains", ".aws", ".ssh"} or part.lower().startswith(".env") or ".keychain" in part.lower()
            for part in transcript.parts
        ) or not stat.S_ISREG(transcript.stat().st_mode):
            raise ValueError("unsupported transcript path")
        fd = os.open(transcript, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, encoding="utf-8") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError("unsupported transcript type")
            if transcript.suffix.lower() == ".json":
                parsed = json.load(handle)
                rows = parsed if isinstance(parsed, list) else [parsed]
                return _transcript_usage(rows)
            return _transcript_usage(_json_lines(handle))
    except (OSError, ValueError, UnicodeError):
        return token_report(None, reason="Host transcript was unavailable or unsupported")


def _json_lines(handle):
    for line in handle:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def _transcript_usage(rows) -> dict:
    cumulative = {}
    responses = {}
    complete_turns = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        total, delta = usage_fields(row)
        if total or row.get("type") == "session.completed" and delta:
            cumulative = total or delta
        elif row.get("type") == "turn.completed" and delta:
            complete_turns[str(row.get("turn_id") or row.get("id") or index)] = delta
        elif delta:
            message = row.get("message") if isinstance(row.get("message"), dict) else {}
            responses[str(message.get("id") or row.get("message_id") or row.get("id") or index)] = delta
    if cumulative:
        return cumulative
    combined = {}
    for delta in (complete_turns or responses).values():
        for key, value in delta.items():
            combined[key] = combined.get(key, 0) + value
    return token_report(combined, reason="Host transcript contained no numeric token usage")


# Session measurement policy. Noise must exceed both the floor and baseline percentage.
#
# Floors are per measured dimension: bytes for storage/RSS and percentage points
# for CPU. Counts have no noise allowance. The minimum window covers one quick
# handoff without treating a baseline captured at teardown as a valid comparison.

MIN_HEALTH_WINDOW_SECONDS = 15
HOOK_DEDUPE_BUCKET_SECONDS = 2
HOOK_PROCESS_PROBE_TIMEOUT_SECONDS = 0.2
HOOK_QUEUE_LOCK_TIMEOUT_SECONDS = 0.15
STOP_GRACE_SECONDS = 0.4
START_FOOTPRINT_BUDGET_SECONDS = 2.0
NOISE = {
    "disk_bytes": (64 * 1024, 0.01),
    "memory_bytes": (8 * 1024 * 1024, 0.05),
    "cpu_percent": (2, 0.10),
}


def metric_off(key: str, before: int, after: int) -> bool:
    absolute, relative = NOISE.get(key, (0, 0))
    return after - before > max(absolute, abs(before) * relative)
