"""Session start and close, baseline measurements and host lifecycle adapters."""

from __future__ import annotations

import json
import os
import re
import select
import shlex
import stat
import subprocess
import sys
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .core import atomic_write_text, exclusive_lock, SchemaError
from .coverage_ledger import append_diagnostic, record_cue, record_pass
from .storage import (
    cache_paths_from_json,
    changed_footprint,
    footprint_mark,
    footprint_report,
    default_tmp_dirs,
    diff_footprint,
    measurement_cache_roots,
    merge_cache_paths,
    read_caches,
    snapshot_scratch,
    snapshot_tmp_baseline,
)
from .hook_queue import append_record, consume_pending, enqueue_hook, hook_event, is_checkpoint, is_end
from .project_root import skills_may_act, trace_project_root
from .session import (
    bind_host,
    cli_identity,
    close_record,
    counts,
    env_id,
    host_tokens,
    new_session,
    parse_stamp,
    payload_ids,
    process_context,
    read_baseline,
    read_session,
    session_file,
    token_report,
    trace_estimate,
    workloads_file,
    write_baseline,
    write_session,
)
from .core import (
    END_FOOTPRINT_BUDGET_SECONDS,
    HOOK_DEDUPE_BUCKET_SECONDS,
    HOOK_PROCESS_PROBE_TIMEOUT_SECONDS,
    START_FOOTPRINT_BUDGET_SECONDS,
)
from .wake import assess_project_wake, format_wake_hook_output
from .workloads import anchor_matches, list_processes, ProcessFact, stop_session_workloads


# Cheap session baseline and end-of-session health report. No sampler daemon.
#
# Container and simulator counts are measurement probes for those session
# dimensions: ``docker ps -q`` and ``xcrun simctl list devices booted`` count
# whatever those tools report. They are not a list of names that count. Ports
# have no probe, so that reading stays 0 instead of a guessed port list.

def _count_lines(command: list[str], timeout: float = 1.5) -> int:
    try:
        out = subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return 0
    return sum(1 for line in out.splitlines() if line.strip())


def capture_point(
    *,
    owned_pids: list[int] | None = None,
    disk_bytes: int = 0,
    include_host_counts: bool = True,
) -> dict[str, int]:
    """One reading. Host container and simulator counts are best-effort."""
    pids = list(owned_pids or [])
    memory = 0
    cpu = 0
    if pids:
        try:
            out = subprocess.check_output(
                ["ps", "-o", "pid=,rss=,%cpu=", "-p", ",".join(str(pid) for pid in pids)],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            out = ""
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 3:
                continue
            try:
                memory += int(parts[1]) * 1024
                cpu += int(float(parts[2]))
            except ValueError:
                continue
    containers = 0
    simulators = 0
    if include_host_counts:
        containers = _count_lines(["docker", "ps", "-q"])
        if sys.platform == "darwin":
            simulators = _count_lines(["xcrun", "simctl", "list", "devices", "booted"])
    return {
        "processes": len(pids),
        "ports": 0,
        "containers": containers,
        "simulators": simulators,
        "memory_bytes": memory,
        "cpu_percent": cpu,
        "disk_bytes": disk_bytes,
        "tokens": 0,
    }


def _load_owned(project_root: Path, session_id: str) -> list[ProcessFact]:
    path = workloads_file(project_root, session_id)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = data if isinstance(data, list) else data.get("workloads") if isinstance(data, dict) else []
    owned: list[ProcessFact] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        try:
            owned.append(
                ProcessFact(
                    pid=int(row["pid"]),
                    ppid=int(row.get("ppid") or 0),
                    pgid=int(row.get("pgid") or 0),
                    started_at=str(row.get("started_at") or ""),
                    cwd=str(row.get("cwd") or ""),
                    command=str(row.get("command") or ""),
                    kind=str(row.get("kind") or "process"),
                    birth=row.get("birth"),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return owned


def _keep_kinds(project_root: Path) -> set[str]:
    path = project_root / ".trace" / "preferences.json"
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    kinds = data.get("keep_workload_kinds") if isinstance(data, dict) else []
    if not isinstance(kinds, list):
        return set()
    return {str(kind).strip().lower() for kind in kinds if str(kind).strip()}


def _path_list(values: list[str] | None) -> list[Path]:
    paths: list[Path] = []
    for value in values or []:
        text = str(value).strip()
        if text:
            paths.append(Path(text).expanduser())
    return paths


def _outside_caches(project: Path, *groups: list[Path]) -> list[Path]:
    return [path for path in merge_cache_paths(*groups)
            if path.resolve() != project and project not in path.resolve().parents
            and path.resolve() not in project.parents]


def _baseline_facts(raw: Any) -> list[ProcessFact] | None:
    if not isinstance(raw, list):
        return None
    rows: list[ProcessFact] = []
    for row in raw:
        if not isinstance(row, dict) or "pid" not in row:
            continue
        try:
            rows.append(
                ProcessFact(
                    pid=int(row["pid"]),
                    ppid=int(row.get("ppid") or 0),
                    pgid=int(row.get("pgid") or 0),
                    started_at=str(row.get("started_at") or ""),
                    cwd=str(row.get("cwd") or ""),
                    command=str(row.get("command") or ""),
                )
            )
        except (TypeError, ValueError):
            continue
    return rows


def open_session(project_root: Path | str, *, session_id: str, **options) -> dict[str, Any]:
    root = trace_project_root(project_root)
    with exclusive_lock(session_file(root, session_id)):
        return _open_session(root, session_id=session_id, **options)


def _open_session(
    project_root: Path | str,
    *,
    session_id: str,
    project_id: str,
    agent: str = "unknown",
    metrics: dict[str, Any] | None = None,
    outside: dict[str, Any] | None = None,
    measure_footprint: bool = True,
    cache_paths: list[str] | None = None,
    platform_cache_roots: list[Path] | None = None,
    tmp_dirs: list[Path] | None = None,
    late_open: bool = False,
    process_rows: list[ProcessFact] | None = None,
    captured_at: str | None = None,
    host_anchor: dict | None = None,
    require_host_link: bool = False,
    reopen: bool = False,
) -> dict[str, Any]:
    root = Path(project_root)
    previous = read_session(root, session_id) if session_file(root, session_id).exists() else None
    if previous and (not reopen or not previous.get("ended_at")):
        if cache_paths and not previous.get("ended_at"):
            stored = _path_list(previous.get("cache_paths"))
            roots = _outside_caches(root, stored, cache_paths_from_json({"cache_paths": cache_paths}))
            existing = {path.resolve() for path in stored}
            added = [path for path in roots if path.resolve() not in existing]
            if added:
                previous["cache_paths"] = [str(path) for path in roots]
                baseline = read_baseline(root, previous)
                baseline.setdefault("footprint_mark", {}).setdefault("caches", {}).update(
                    read_caches(added, deadline=time.monotonic() + START_FOOTPRINT_BUDGET_SECONDS))
                write_baseline(root, session_id, baseline)
                previous.setdefault("late_cache_paths", []).extend(str(path) for path in added)
                write_session(root, previous)
        return previous
    captured_at = captured_at or datetime.now(timezone.utc).isoformat()
    process_rows = list_processes() if process_rows is None else process_rows
    point = metrics if metrics is not None else capture_point(include_host_counts=measure_footprint)
    extra = cache_paths_from_json({"cache_paths": list(cache_paths or [])})
    platform = measurement_cache_roots() if platform_cache_roots is None else list(platform_cache_roots)
    scratch_roots = list(tmp_dirs) if tmp_dirs is not None else default_tmp_dirs()
    roots = _outside_caches(root, platform if measure_footprint else [], extra)
    mark: dict[str, Any] = {"caches": {}, "scratch": {}, "tmp_baseline": {}}
    document = new_session(
        session_id=session_id,
        project_id=project_id,
        project_root=str(root),
        agent=agent,
        metrics=point,
        captured_at=captured_at,
        outside=outside,
    )
    if measure_footprint:
        deadline = time.monotonic() + START_FOOTPRINT_BUDGET_SECONDS
        entries = footprint_mark(root, platform, deadline)
        caches = read_caches(roots, deadline=deadline)
        mark = {
            "caches": caches,
            "entries": entries,
            "discover_platform_roots": platform_cache_roots is None,
            "tmp_baseline": snapshot_tmp_baseline(scratch_roots, budget_s=max(0, deadline - time.monotonic()),
                                                  project=root),
        }
        if outside is None:
            document["outside_project"] = footprint_report([
                *entries["unavailable"], *(size for size in caches.values() if isinstance(size, dict)),
            ])
    elif tmp_dirs is None:
        scratch_roots = []
    document["cache_paths"] = [str(path) for path in roots]
    document["tmp_dirs"] = [str(path) for path in scratch_roots]
    process_baseline = [{"pid": row.pid, "started_at": row.started_at} for row in process_rows]
    write_baseline(root, session_id, {"process_baseline": process_baseline or None, "footprint_mark": mark})
    document["process_baseline_available"] = bool(process_baseline)
    document["late_open"] = late_open
    document["host_anchor"] = host_anchor
    document["require_host_link"] = require_host_link
    document["tokens"]["trace"] = measured_trace(root, session_id)
    if previous:
        history = session_file(root, session_id).with_suffix(".windows.jsonl")
        for window in previous.get("previous_windows", []):
            append_record(history, window)
        append_record(history, {key: previous.get(key) for key in (
            "started_at", "ended_at", "health", "tokens", "stopped", "kept", "candidates",
        )})
    write_session(root, document)
    return document


def close_session(project_root: Path | str, *, session_id: str, **options) -> dict[str, Any]:
    root = trace_project_root(project_root)
    with exclusive_lock(session_file(root, session_id)):
        return _close_session(root, session_id=session_id, **options)


def _close_session(
    project_root: Path | str,
    *,
    session_id: str,
    metrics: dict[str, Any] | None = None,
    setup_before: int = 0,
    setup_after: int = 0,
    tokens: dict[str, Any] | None = None,
    transcript_samples: list[dict] | None = None,
    local_adapter: bool = False,
    late_close_reason: str | None = None,
    stop: bool = True,
    live: list[ProcessFact] | None = None,
    measure_footprint: bool = True,
    cache_paths: list[str] | None = None,
    platform_cache_roots: list[Path] | None = None,
    tmp_dirs: list[Path] | None = None,
    aliases: list[str] | None = None,
    agent: str = "unknown",
    host_anchor: dict | None = None,
    ended_at: str | None = None,
    provenance_started_at: str | None = None,
) -> dict[str, Any]:
    root = Path(project_root)
    missing_start = not session_file(root, session_id).exists()
    if missing_start:
        _open_session(root, session_id=session_id, project_id=root.name, agent=agent,
                      late_open=True, host_anchor=host_anchor, require_host_link=True, captured_at=ended_at,
                      measure_footprint=measure_footprint, platform_cache_roots=platform_cache_roots,
                      cache_paths=cache_paths, tmp_dirs=tmp_dirs)
    document = read_session(root, session_id)
    ended, started = parse_stamp(ended_at), parse_stamp(document.get("started_at"))
    if ended and started and ended < started:
        return document
    _update_usage(root, document, tokens=tokens, transcript_samples=transcript_samples,
                  agent=agent, local_adapter=local_adapter, stamp=ended_at, final=True)
    if document.get("ended_at"):
        write_session(root, document)
        return document
    if late_close_reason:
        document.update(late_close=True, late_close_reason=late_close_reason)
    owned = [row for identifier in dict.fromkeys([session_id, *(aliases or [])])
             for row in _load_owned(root, identifier)]
    stopped: list[dict] = []
    kept: list[dict] = []
    candidates: list[dict] = []
    result: dict = {}
    sidecar = read_baseline(root, document)
    baseline = _baseline_facts(sidecar.get("process_baseline"))
    document["process_baseline_available"] = baseline is not None
    cutoff = document["started_at"]
    if (missing_start or document.get("late_open")) and provenance_started_at:
        cutoff = provenance_started_at
    if stop and not document.get("stop_phase"):
        result = stop_session_workloads(
            owned,
            project_root=str(root),
            session_started_at=cutoff,
            session_ended_at=ended_at,
            keep_kinds=_keep_kinds(root),
            baseline=baseline,
            exclude_baseline_notes=not document.get("late_open"),
            allow_detached=not _other_open_session(root, session_id, ended_at),
            live=live,
            host_anchor=document.get("host_anchor") or host_anchor,
            require_host_link=document.get("require_host_link", True),
        )
        document["stop_phase"] = result
        write_session(root, document)
    if stop:
        result = document["stop_phase"]
        stopped = result["stopped"]
        kept = result["kept"]
        candidates = [*result["candidates"], *result["unresolved"]]
    mark = sidecar.get("footprint_mark") or {}
    captured_end = ended_at or datetime.now(timezone.utc).isoformat()
    if measure_footprint:
        deadline = time.monotonic() + END_FOOTPRINT_BUDGET_SECONDS
        stored_caches = _path_list(document.get("cache_paths"))
        extra = cache_paths_from_json({"cache_paths": list(cache_paths or [])})
        platform = (platform_cache_roots if platform_cache_roots is not None else
                    measurement_cache_roots() if mark.get("discover_platform_roots", not mark.get("entries")) else
                    [])
        roots = _outside_caches(root, stored_caches, platform, extra)
        stored_tmp = _path_list(document.get("tmp_dirs"))
        scratch_roots = (list(tmp_dirs) if tmp_dirs is not None else
                         stored_tmp if "tmp_dirs" in document else default_tmp_dirs())
        before_caches = mark.get("caches") or {}
        for path in document.get("late_cache_paths", []):
            before_caches[path] = {"reason": "Cache size was first recorded after SessionStart"}
        before_scratch = {**(mark.get("scratch") or {}), **(mark.get("tmp_baseline") or {})}
        # Keep a bounded aggregate reading for explicit/platform cache scopes.
        # Entry evidence gets its own deadline share so an unreadable root cannot starve it.
        after_caches = read_caches(roots, deadline=min(deadline, time.monotonic() + END_FOOTPRINT_BUDGET_SECONDS / 2))
        comparable = {name: isinstance(before_caches.get(name), int) and isinstance(size, int)
                      for name, size in after_caches.items()}
        changed = changed_footprint(mark.get("entries") or {}, root, document["started_at"], captured_end,
                                    comparable, deadline, platform)
        after_scratch = snapshot_scratch(scratch_roots, session_started_at=document["started_at"],
                                         session_ended_at=captured_end, deadline=deadline, project=root)
        aggregates = diff_footprint(before_caches, after_caches, before_scratch, after_scratch)
        outside = footprint_report([*aggregates["parts"], *changed])
        disk_extra = outside["measured_growth_bytes"]
    else:
        outside = document.get("outside_project") or footprint_report([])
        disk_extra = 0
    if metrics is None:
        remaining = {row["pid"] for row in [*kept, *result.get("unresolved", [])]} if stop else set()
        disk_baseline = document["baseline"]["metrics"].get("disk_bytes", 0)
        point = capture_point(owned_pids=sorted(remaining), disk_bytes=disk_baseline + (disk_extra or 0),
                              include_host_counts=measure_footprint)
    else:
        point = dict(metrics)
        point["disk_bytes"] = int(point.get("disk_bytes") or 0) + int(disk_extra)
    closed = close_record(
        document,
        metrics=point,
        captured_at=captured_end,
        setup_before=setup_before,
        setup_after=setup_after,
        tokens=document["tokens"],
        outside=outside,
        stopped=stopped,
        kept=kept,
        candidates=candidates,
    )
    if "process_baseline" in closed or "footprint_mark" in closed:
        write_baseline(root, session_id, sidecar)
        closed.pop("process_baseline", None)
        closed.pop("footprint_mark", None)
    closed.pop("stop_phase", None)
    write_session(root, closed)
    return closed


# Resolve a session command against its current host or headless process.

LATE_WARNING = "Warning: Trace session opened late (late_open: true). Health is partial."


def resolve(project_root: Path, requested: str | None):
    root = trace_project_root(project_root)
    if not skills_may_act(root):
        raise ValueError("Project is not Trace-configured or is opted out")
    rows = list_processes()
    identifier, aliases, anchor = cli_identity(root, requested, rows)
    return root, identifier, aliases, anchor, rows


def ensure_window(root, identifier, anchor, rows, *, project_id=None, agent="unknown", cache_paths=None):
    missing = not session_file(root, identifier).is_file()
    document = open_session(root, session_id=identifier, project_id=project_id or root.name,
                            agent=agent, cache_paths=cache_paths, late_open=True,
                            host_anchor=anchor, require_host_link=True, process_rows=rows)
    if missing and document.get("late_open"):
        print(LATE_WARNING, file=sys.stderr)
    return document


# Start and close Trace windows at host lifecycle boundaries.

def read_payload() -> dict:
    """Read one JSON object without waiting for hosts that leave stdin open."""
    if sys.stdin.isatty():
        return {}
    fd = sys.stdin.fileno()
    data = bytearray()
    while select.select([fd], [], [], 0.05)[0]:
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        data.extend(chunk)
        try:
            parsed = json.loads(data)
        except (ValueError, UnicodeError):
            continue
        return parsed if isinstance(parsed, dict) else {}
    return {}


def project_for(payload: dict) -> tuple[Path, Path]:
    cwd = os.environ.get("TRACE_PROJECT") or payload.get("cwd") or Path.cwd()
    work = Path(cwd).expanduser().resolve()
    root = trace_project_root(work)
    roots = payload.get("workspace_roots")
    if not payload.get("cwd") and not os.environ.get("TRACE_PROJECT") and isinstance(roots, list) and len(roots) == 1:
        workspace = Path(roots[0]).expanduser().resolve()
        return trace_project_root(workspace), workspace
    return root, work


def effective_host(configured: str, payload: dict) -> str:
    if payload.get("cursor_version"):
        return "cursor"
    # Codex deliberately exports CLAUDE_PLUGIN_ROOT for compatibility. Old
    # marketplace copies can still pass --host claude under that runtime.
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("PLUGIN_ROOT"):
        return "codex"
    return configured or os.environ.get("TRACE_HOST") or "unknown"


def cli_path(root: Path) -> Path:
    local = root / ".trace" / "bin" / "tracectl"
    return local if local.is_file() else Path(__file__).parent / "scripts" / "tracectl"


def start(payload: dict, configured_host: str) -> dict:
    captured_at = datetime.now(timezone.utc).isoformat()
    root, work = project_for(payload)
    if not skills_may_act(root):
        return {}
    host = effective_host(configured_host, payload)
    rows = list_processes()
    anchor, fallback = process_context(rows)
    ids = payload_ids(payload)
    explicit = (ids[0] if ids else "") or env_id()
    identifier = explicit or fallback
    if explicit:
        bind_host(root, fallback, explicit)
    cache_paths = [str(path) for path in cache_paths_from_json({"cache_paths": payload.get("cache_paths", [])})]
    document = open_session(root, session_id=identifier, project_id=root.name, agent=host,
                            process_rows=rows, captured_at=captured_at, late_open=not bool(explicit),
                            host_anchor=anchor, require_host_link=True, cache_paths=cache_paths, reopen=True)
    close_abandoned(root, exclude=identifier, cutoff=captured_at)
    assessment = assess_project_wake(root)
    consumed = consume_pending(root, include_unscoped=True)
    if consumed:
        record_pass(root, drained=consumed, host=host, source="session-start")
    executable = shlex.quote(str(cli_path(root)))
    scoped = f"{executable} brief --session-id {shlex.quote(identifier)} --project-root {shlex.quote(str(work))}"
    warning = " Warning: this session opened late and its health baseline is partial." if document.get("late_open") else ""
    assessment["message"] = (
        f"Trace session {identifier}. Run `{scoped}`."
        f"{warning}\n{assessment.get('message') or ''}"
    ).strip()
    assessment["wake"] = True
    rendered = format_wake_hook_output(assessment, host=host)
    session_env = {"TRACE_SESSION_ID": identifier,
                   "PATH": str(cli_path(root).parent) + os.pathsep + os.environ.get("PATH", "")}
    if host == "cursor":
        rendered["env"] = session_env
    elif host == "claude" and os.environ.get("CLAUDE_ENV_FILE"):
        try:
            path = Path(os.environ["CLAUDE_ENV_FILE"])
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "a", encoding="utf-8") as handle:
                if stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                    handle.writelines(f"export {key}={shlex.quote(value)}\n" for key, value in session_env.items())
        except OSError:
            pass
    context = rendered.get("additional_context") or rendered.get("hookSpecificOutput", {}).get("additionalContext")
    if isinstance(context, str):
        record_cli_usage(root, identifier, "session-start-hook", len(context.encode("utf-8")), 0)
    return rendered


def enqueue(payload: dict, configured_host: str, event: str, adapter: Path) -> None:
    root, work = project_for(payload)
    if not (root / ".trace").is_dir() or (root / ".trace" / "opt-out").is_file():
        return
    name = hook_event(payload, event)
    local_adapter = adapter.resolve().is_relative_to(root / ".trace" / "hooks")
    host = configured_host if local_adapter and configured_host else effective_host(configured_host, payload)
    ids = payload_ids(payload)
    identifier = (ids[0] if ids else "") or env_id()
    anchor, fallback = (None, "")
    if not identifier:
        anchor, fallback = process_context(list_processes(timeout=HOOK_PROCESS_PROBE_TIMEOUT_SECONDS))
        if session_file(root, fallback).is_file():
            identifier = fallback
    if identifier and identifier not in ids:
        ids.append(identifier)
    stamp = datetime.now(timezone.utc).isoformat()
    meta = {"hook_event_name": name}
    if identifier:
        meta["session_id"] = identifier
    if isinstance(payload.get("cwd"), str):
        meta["cwd"] = str(work)
    record = {"schema_version": 1, "kind": "hook", "event": name, "host": host,
              "project": str(root), "enqueued_at": stamp, "meta": meta, "local_adapter": local_adapter}
    managed = skills_may_act(root) and (is_end(record) or is_checkpoint(record)) and bool(identifier)
    if managed:
        record["lifecycle"] = True
    if not managed:
        _record_hook(root, record)
        return
    if not fallback:
        anchor, fallback = process_context(list_processes(timeout=HOOK_PROCESS_PROBE_TIMEOUT_SECONDS))
    cumulative, delta = usage_fields(payload)
    data = {"usage": cumulative or delta}
    transcript = payload.get("transcript_path") or payload.get("transcriptPath")
    if isinstance(transcript, str):
        data["transcript_path"] = transcript
    duration = payload.get("duration_ms", payload.get("durationMs"))
    cutoff = None
    if type(duration) is int and duration > 0:
        try:
            cutoff = (parse_stamp(stamp) - timedelta(milliseconds=duration)).isoformat()
        except OverflowError:
            pass
    packet = {"project": str(root), "work": str(work), "ids": [*ids, fallback],
              "stamp": stamp, "host": host, "data": data, "anchor": anchor, "cue": record,
              "provenance_started_at": cutoff}
    if os.environ.get("TRACE_HOOK_SYNC") == "1":
        finish(packet)
        return
    log = root / ".trace" / "tmp" / "hook-worker.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(log, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        subprocess.Popen([sys.executable, str(adapter), "--worker", json.dumps(packet)],
                         stdin=subprocess.DEVNULL, stdout=handle, stderr=handle, start_new_session=True)


def _record_hook(root: Path, record: dict) -> bool:
    home = Path(os.environ.get("TRACE_HOME", str(Path.home() / ".trace")))
    if not enqueue_hook(root, home, record):
        return False
    try:
        record_cue(root, session_id=record["meta"].get("session_id", ""), host=record["host"],
                   event=record["event"], enqueued_at=record["enqueued_at"], meta=record["meta"])
    except OSError:
        pass
    return True


def finish(packet: dict) -> dict:
    root = Path(packet["project"])
    if not skills_may_act(root):
        return {}
    cue = packet["cue"]
    _record_hook(root, cue)
    identifier, *aliases = packet["ids"]
    tokens, samples = read_host_session(packet["data"], Path(packet["work"]), packet["host"], identifier)
    options = dict(tokens=tokens, transcript_samples=samples, agent=packet["host"],
                   local_adapter=cue.get("local_adapter", False))
    checkpoint = is_checkpoint(cue)
    if checkpoint:
        result = checkpoint_usage(root, identifier, stamp=packet["stamp"], host_anchor=packet["anchor"],
                                  open_missing=True, **options)
    else:
        result = close_session(root, session_id=identifier, aliases=aliases, host_anchor=packet["anchor"],
                               ended_at=packet["stamp"], provenance_started_at=packet["provenance_started_at"],
                               **options)
    handled = consume_pending(root, session_ids={identifier, *aliases}, before=parse_stamp(packet["stamp"]),
                              checkpoint_only=checkpoint)
    if handled:
        record_pass(root, session_ids=[identifier], drained=handled, host=packet["host"],
                    source="stop-checkpoint" if checkpoint else "session-end")
    return result


def diagnose(exc: Exception) -> None:
    # Hook diagnostics contain the failure type only, never host payload or transcript text.
    try:
        root, _ = project_for({})
        if (root / ".trace").is_dir():
            append_diagnostic(root, f"lifecycle hook failed: {type(exc).__name__}")
    except OSError:
        pass


def _session_documents(root: Path):
    for path in (root / ".trace" / "sessions").glob("*.json"):
        if "." in path.stem:
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if path == session_file(root, document["session_id"]):
                yield path, document
        except (KeyError, OSError, TypeError, ValueError):
            continue


def _other_open_session(root: Path, identifier: str, cutoff: str | None) -> bool:
    end = parse_stamp(cutoff)
    for _, document in _session_documents(root):
        if document["session_id"] == identifier or document.get("ended_at"):
            continue
        began = parse_stamp(document.get("started_at"))
        if not end or not began or began < end:
            return True
    return False


def close_abandoned(root: Path, *, exclude: str | None = None, cutoff: str | None = None) -> None:
    """Recover sessions whose recorded host identity is gone."""
    cutoff = cutoff or datetime.now(timezone.utc).isoformat()
    end = parse_stamp(cutoff)
    for path, candidate in _session_documents(root):
        identifier = candidate["session_id"]
        anchor = candidate.get("host_anchor")
        started = parse_stamp(candidate.get("started_at"))
        if (candidate.get("ended_at") or identifier == exclude or not isinstance(anchor, dict)
                or not started or not end or started >= end):
            continue
        try:
            with exclusive_lock(path):
                current = read_session(root, identifier)
                if current.get("ended_at") or current.get("host_anchor") != anchor:
                    continue
                rows = list_processes()
                if not rows or any(anchor_matches(row, anchor, check_group=False)
                                   and not row.state.startswith("Z") for row in rows):
                    continue
                tokens, samples = read_host_session({}, root, current.get("agent", "unknown"), identifier)
                _close_session(root, session_id=identifier, ended_at=cutoff, tokens=tokens,
                               transcript_samples=samples,
                               late_close_reason="The recorded host process exited without SessionEnd")
            handled = consume_pending(root, session_ids={identifier}, before=parse_stamp(cutoff))
            if handled:
                record_pass(root, session_ids=[identifier], drained=handled, source="late-session-end")
        except (KeyError, OSError, TypeError, ValueError, SchemaError):
            continue


# CLI output is metered outside helper dispatch so failures and verbose requests
# are included. The session lock orders append, checkpoints, and SessionEnd.

def _usage_file(root: Path, identifier: str, suffix: str) -> Path:
    return session_file(root, identifier).with_suffix(suffix)


def measured_trace(root: Path, identifier: str) -> dict:
    calls_path = _usage_file(root, identifier, ".usage.jsonl")
    transcript_path = _usage_file(root, identifier, ".transcript.json")
    calls = []
    if calls_path.is_file():
        with calls_path.open(encoding="utf-8") as handle:
            calls = [row for row in _json_lines(handle) if isinstance(row, dict)]
    if not transcript_path.is_file():
        return trace_estimate(calls)
    transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
    matched = set()
    # The transcript can wrap several CLI invocations in a single tool call.
    # Use the larger of its output size and the matched CLI receipts.
    positions: dict[str, list[int]] = {}
    for index, call in enumerate(calls):
        positions.setdefault(call["command"], []).append(index)
    queues = {name: deque(indices) for name, indices in positions.items()}
    samples = []
    for entry in transcript:
        indices = [queues[name].popleft() for name in entry["commands"] if queues.get(name)]
        matched.update(indices)
        metered = sum(calls[index]["stdout_bytes"] + calls[index]["stderr_bytes"] for index in indices)
        samples.append({**entry, "stdout_bytes": max(entry["stdout_bytes"], metered)})
    # Position unobserved CLI receipts conservatively using the CLI call order.
    transcript_turns = max((entry["remaining_turns"] for entry in transcript), default=0)
    samples.extend(
        dict(call, remaining_turns=max(len(calls) - index, transcript_turns)
             if call["command"] == "session-start-hook" else len(calls) - index)
        for index, call in enumerate(calls) if index not in matched
    )
    return trace_estimate(samples, transcript=True)


def _update_usage(root: Path, document: dict, *, tokens: dict | None = None,
                  transcript_samples: list[dict] | None = None, agent: str = "unknown",
                  local_adapter: bool = False, stamp: str | None = None, final: bool = False) -> None:
    identifier = document["session_id"]
    stamp = stamp or datetime.now(timezone.utc).isoformat()
    previous = document.get("usage_checkpoint") or {}
    incoming = host_tokens(tokens)
    known = "status" not in incoming
    old = host_tokens(document.get("tokens"))
    old_stamp, new_stamp = parse_stamp(previous.get("at")), parse_stamp(stamp)
    newer = old_stamp is None or (new_stamp is not None and new_stamp >= old_stamp)
    authoritative = final and not previous.get("final")
    preferred = local_adapter and not previous.get("local_adapter")
    delta = abs((new_stamp - old_stamp).total_seconds()) if old_stamp and new_stamp else 0
    within_checkpoint = delta < HOOK_DEDUPE_BUCKET_SECONDS
    same_hook = final == bool(previous.get("final")) and within_checkpoint
    suppressed_duplicate = same_hook and previous.get("local_adapter") and not local_adapter
    ordered = (final or not previous.get("final")) and (newer or authoritative or preferred and same_hook)
    if tokens is not None and (known or "status" in old) and not suppressed_duplicate and (ordered or "status" in old):
        old = incoming
        document["usage_checkpoint"] = {"at": stamp, "final": final, "local_adapter": local_adapter}
    if agent != "unknown" and (local_adapter or not document.get("local_adapter")):
        document["agent"] = agent
        if local_adapter:
            document["local_adapter"] = True
    if transcript_samples is not None:
        path = _usage_file(root, identifier, ".transcript.json")
        prior = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        if len(transcript_samples) >= len(prior):
            atomic_write_text(path, json.dumps(transcript_samples, separators=(",", ":")) + "\n")
    document["tokens"] = token_report(old, trace=measured_trace(root, identifier))


def checkpoint_usage(root: Path, identifier: str, *, open_missing: bool = False,
                     host_anchor: dict | None = None, **options) -> dict:
    path = session_file(root, identifier)
    with exclusive_lock(path):
        if not path.is_file() and open_missing:
            _open_session(root, session_id=identifier, project_id=root.name, late_open=True,
                          host_anchor=host_anchor, require_host_link=True, captured_at=options.get("stamp"),
                          measure_footprint=False, process_rows=[])
        document = read_session(root, identifier)
        begun, checkpoint = parse_stamp(document.get("started_at")), parse_stamp(options.get("stamp"))
        if begun and checkpoint and checkpoint < begun:
            return document
        _update_usage(root, document, **options)
        write_session(root, document)
        return document


def record_cli_usage(root: Path, identifier: str, command: str, stdout_bytes: int, stderr_bytes: int) -> None:
    with exclusive_lock(session_file(root, identifier)):
        path = _usage_file(root, identifier, ".usage.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        append_record(path, {"command": command, "stdout_bytes": stdout_bytes, "stderr_bytes": stderr_bytes})
        if session_file(root, identifier).is_file():
            document = read_session(root, identifier)
            document["tokens"] = token_report(document.get("tokens"), trace=measured_trace(root, identifier))
            write_session(root, document)


def session_summary(document: dict) -> str:
    usage = token_report(document.get("tokens"))
    host = usage["host"]
    total = host.get("total")
    host_label = str(total) if total is not None else (
        ", ".join(f"{key} {host[key]}" for key in ("input", "output", "cached") if key in host) or "unknown"
    )
    health = document.get("health") or {}
    state = health.get("label") or ("Late baseline" if document.get("late_open") else "Open")
    trace = usage["trace"]
    return (f'Session {document["session_id"]} · {state} · Host tokens {host_label} · '
            f'Trace ~{trace["direct_estimate"]} direct / ~{trace["context_estimate"]} with context')


def footprint_summary(document: dict) -> str:
    outside = document.get("outside_project") or {}
    growth = outside.get("measured_growth_bytes", outside.get("bytes"))
    measured = f"{growth:,} B" if isinstance(growth, int) else "—"
    return (f'Measured outside growth {measured} · '
            f'{len(outside.get("unknown_start", []))} changed with unknown start · '
            f'{len(outside.get("unmeasured", []))} unmeasured')


# Host adapters translate documented transcript/stream shapes to numeric usage
# and Trace output sizes. Neither tool content nor host messages are persisted.

def usage_fields(row: dict) -> tuple[dict, dict]:
    nodes = [row]
    while nodes:
        node = nodes.pop(0)
        keys = {key.replace("_", "").lower(): value for key, value in node.items()}
        for key in ("totaltokenusage", "totalusage", "cumulativeusage"):
            total = keys.get(key)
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


def _json_lines(handle):
    for line in handle:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def _safe_input_path(spec: str, project: Path, extensions: set[str]) -> Path:
    path = Path(spec).expanduser()
    if not path.is_absolute():
        path = project / path
    resolved = path.resolve(strict=True)
    if resolved.suffix.lower() not in extensions or any(
        part.lower() in {"auth.json", "credentials.json", "keychain", "keychains", ".aws", ".ssh"}
        or part.lower().startswith(".env") or ".keychain" in part.lower()
        for candidate in (path, resolved) for part in candidate.parts
    ) or not stat.S_ISREG(resolved.stat().st_mode):
        raise ValueError("Unsupported usage input path")
    return resolved


def _transcript_rows(spec: str, project: Path):
    path = _safe_input_path(spec, project, {".json", ".jsonl", ".ndjson"})
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("Unsupported usage input type")
        if path.suffix.lower() == ".json":
            value = json.load(handle)
            yield from value if isinstance(value, list) else [value]
        else:
            yield from _json_lines(handle)


def _default_transcript(host: str, identifier: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier):
        return None
    if host == "codex":
        sessions = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser() / "sessions"
        pattern = f"rollout-*-{identifier}.jsonl"
        matches = [*sessions.glob(pattern), *sessions.glob(f"*/*/*/{pattern}")]
    elif host == "claude":
        projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects"
        matches = list(projects.glob(f"*/{identifier}.jsonl"))
    else:
        return None
    return str(max(matches, key=lambda path: path.name)) if matches else None


_CLI_CALL = re.compile(r"(?:^|[\s/'\"])(tracectl)(?=[\s'\"]|$)['\"]?\s+([a-z][\w-]*)")
_TRACE_PATH = re.compile(
    r"(?:^|[\s/'\"])(?:\.trace(?:[/\s'\"$]|$)|trace-shared/|"
    r"(?:\.cursor/skills/|\.claude/skills/|\.agents/skills/|skills/)"
    r"(?:trace(?:-hygienic-setup|-memory-writer|-session-end)?|hygienic-setup|session-end-cleanup|memory-writer)"
    r"(?:[/\s'\"$]|$))"
)


def _sample(args, output, turn: int, samples: list[dict]) -> None:
    command = args.get("command", "") if isinstance(args, dict) else args
    reference = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
    commands = []
    if isinstance(command, str):
        commands = [match[1].replace("_", "-") for match in _CLI_CALL.findall(command)]
    if not commands and not _TRACE_PATH.search(reference):
        return
    body = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    samples.append({"commands": commands, "stdout_bytes": len(body.encode("utf-8")),
                    "stderr_bytes": 0, "turn": turn})


def _inspect_transcript(rows, identifier: str, *, stream: bool = False) -> tuple[dict, list[dict]]:
    cumulative = {}
    responses = {}
    complete_turns = {}
    samples = []
    pending = {}
    model_calls = set()
    turn = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if row.get("session_id") and identifier and row["session_id"] != identifier:
            continue
        kind = row.get("type")
        total, delta = usage_fields(row)
        if kind == "result" and (total or delta):
            cumulative = total or delta
        elif not stream:
            if total or kind == "session.completed" and delta:
                cumulative = total or delta
            elif kind == "turn.completed" and delta:
                complete_turns[str(row.get("turn_id") or row.get("id") or index)] = delta
            elif delta:
                message = row.get("message") if isinstance(row.get("message"), dict) else {}
                responses[str(message.get("id") or row.get("id") or index)] = delta
        model = row.get("model_call_id")
        if isinstance(model, str) and model not in model_calls:
            model_calls.add(model)
            turn += 1
        if kind == "item.completed":
            item = row.get("item") or {}
            if item.get("type") == "command_execution":
                turn += 1
                _sample(item.get("command", ""), item.get("aggregated_output", ""), turn, samples)
        elif kind == "tool_call" and row.get("subtype") == "completed":
            for entry in (row.get("tool_call") or {}).values():
                if isinstance(entry, dict) and "args" in entry and "result" in entry:
                    _sample(entry["args"], entry["result"], turn, samples)
        elif kind == "response_item":
            item = row.get("payload") or {}
            call = item.get("call_id")
            if call and item.get("type") in {"function_call", "custom_tool_call"}:
                try:
                    args = json.loads(item.get("arguments") or item.get("input") or "{}")
                except (ValueError, TypeError):
                    args = item.get("input") or ""
                pending[call] = args
            elif call in pending and item.get("type") in {"function_call_output", "custom_tool_call_output"}:
                turn += 1
                _sample(pending.pop(call), item.get("output", ""), turn, samples)
        elif kind in {"assistant", "user"}:
            content = (row.get("message") or {}).get("content")
            if isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use" and block.get("id"):
                        pending[block["id"]] = block.get("input") or {}
                    elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                        turn += 1
                        _sample(pending.pop(block["tool_use_id"]), block.get("content", ""), turn, samples)
    for sample in samples:
        sample["remaining_turns"] = max(1, turn - sample.pop("turn") + 1)
    if cumulative:
        return cumulative, samples
    combined = {}
    for delta in (complete_turns or responses).values():
        for key, value in delta.items():
            combined[key] = combined.get(key, 0) + value
    return combined, samples


def read_host_session(payload: dict, project: Path, host: str, identifier: str,
                      *, stream: str | None = None) -> tuple[dict, list[dict] | None]:
    cumulative, direct = usage_fields(payload)
    usage = cumulative or direct
    source = "hook payload"
    samples = None
    transcript = stream or payload.get("transcript_path") or payload.get("transcriptPath")
    if not isinstance(transcript, str) or not transcript:
        transcript = _default_transcript(host, identifier)
    reason = "Host supplied no usage or session transcript"
    if transcript:
        try:
            observed, samples = _inspect_transcript(_transcript_rows(transcript, project), identifier, stream=stream is not None)
            if not usage:
                usage = observed
                source = "stream result" if stream else "host transcript"
            reason = "Host transcript contained no numeric token usage"
        except (OSError, ValueError, UnicodeError):
            reason = "Host transcript was unavailable or unsupported"
    return ({**usage, "source": source} if usage else {"status": "unknown", "reason": reason}), samples
