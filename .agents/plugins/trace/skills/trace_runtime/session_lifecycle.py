"""Explicit Trace session records and baseline measurements."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import exclusive_lock, SchemaError
from .storage import (
    cache_paths_from_json,
    changed_footprint,
    footprint_mark,
    footprint_report,
    default_tmp_dirs,
    diff_footprint,
    measurement_cache_roots,
    merge_cache_paths,
    prune_trace_tmp,
    read_caches,
    snapshot_scratch,
    snapshot_tmp_baseline,
)
from .record_queue import append_record
from .project_root import skills_may_act, trace_project_root
from .session import (
    cli_identity,
    close_record,
    env_id,
    new_session,
    parse_stamp,
    read_baseline,
    read_session,
    session_file,
    workloads_file,
    write_baseline,
    write_session,
)
from .core import (
    END_FOOTPRINT_BUDGET_SECONDS,
    START_FOOTPRINT_BUDGET_SECONDS,
)
from .workloads import anchor_matches, list_processes, ProcessFact, stop_session_workloads
from .usage_tracking import (
    _safe_input_path,
    _update_usage,
    footprint_summary,
    measured_trace,
    read_host_session,
    session_summary,
)


# Cheap session baseline and end-of-session health report. No sampler daemon.


def capture_point(
    *,
    owned_pids: list[int] | None = None,
    disk_bytes: int = 0,
) -> dict[str, int]:
    """One reading of session workloads and process health."""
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
    return {
        "processes": len(pids),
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
                    keep_requested=bool(row.get("keep")),
                    keep_reason=str(row.get("reason") or ""),
                    verified=not row.get("unverified"),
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
    prune_trace_tmp(root)
    previous = read_session(root, session_id) if session_file(root, session_id).exists() else None
    if previous and previous.get("ended_at") and late_open and not reopen:
        old_anchor = previous.get("host_anchor")
        new_anchor = host_anchor
        host_changed = bool(
            isinstance(old_anchor, dict) and isinstance(new_anchor, dict)
            and old_anchor.get("pid") is not None and new_anchor.get("pid") is not None
            and (
                old_anchor.get("pid") != new_anchor.get("pid")
                or (old_anchor.get("started_at") and new_anchor.get("started_at")
                    and old_anchor.get("started_at") != new_anchor.get("started_at"))
                or (old_anchor.get("birth") is not None and new_anchor.get("birth") is not None
                    and old_anchor.get("birth") != new_anchor.get("birth"))
            )
        )
        reopen = host_changed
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
    point = metrics if metrics is not None else capture_point()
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
    if previous and reopen:
        document["provenance_started_at"] = previous.get("provenance_started_at") or previous.get("started_at")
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
    document["reported_cache_paths"] = [str(path) for path in extra]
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
    verified_stops: dict[tuple[int, str], dict] | None = None,
) -> dict[str, Any]:
    root = Path(project_root)
    prune_trace_tmp(root)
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
        document.update(late_close=True, late_close_reason=late_close_reason, close_reason=late_close_reason)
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
    cutoff = document.get("provenance_started_at") or provenance_started_at or document["started_at"]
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
    elif live is not None:
        live_by_pid = {row.pid: row for row in live if not row.state.startswith("Z")}
        keep_kinds = _keep_kinds(root)
        for workload in owned:
            identity = (workload.pid, workload.started_at)
            current = live_by_pid.get(workload.pid)
            if current and current.started_at == workload.started_at:
                observed = {"pid": workload.pid, "started_at": workload.started_at,
                            "kind": workload.kind, "command": workload.command}
                if workload.keep_requested or workload.kind in keep_kinds:
                    kept.append(observed)
                else:
                    candidates.append(observed)
            elif receipt := (verified_stops or {}).get(identity):
                stopped.append(receipt)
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
            before_caches[path] = {"reason": "Cache size was first recorded after the session started"}
        tmp_baseline = mark.get("tmp_baseline") or {}
        tmp_sizes = tmp_baseline.get("sizes") if isinstance(tmp_baseline, dict) else None
        if not isinstance(tmp_sizes, dict):
            tmp_sizes = tmp_baseline if isinstance(tmp_baseline, dict) and "children_count" not in tmp_baseline else {}
        before_scratch = {**(mark.get("scratch") or {}), **tmp_sizes}
        # Keep a bounded aggregate reading for explicit/platform cache scopes.
        # Entry evidence gets its own deadline share so an unreadable root cannot starve it.
        after_caches = read_caches(roots, deadline=min(deadline, time.monotonic() + END_FOOTPRINT_BUDGET_SECONDS / 2))
        comparable = {name: isinstance(before_caches.get(name), int) and isinstance(size, int)
                      for name, size in after_caches.items()}
        project_started_at = document.get("project_baseline_at") or document["started_at"]
        changed = changed_footprint(mark.get("entries") or {}, root, project_started_at, captured_end,
                                    comparable, deadline, platform)
        after_scratch = snapshot_scratch(scratch_roots, session_started_at=project_started_at,
                                         session_ended_at=captured_end, deadline=deadline, project=root)
        aggregates = diff_footprint(before_caches, after_caches, before_scratch, after_scratch)
        reported = set(document.get("reported_cache_paths", [])) | {str(path) for path in extra}
        for part in aggregates["parts"]:
            if part.get("name") in reported and part.get("status") in {"unknown_start", "unmeasured"}:
                part["candidate"] = True
        outside = footprint_report([*aggregates["parts"], *changed])
        disk_extra = outside["measured_growth_bytes"]
    else:
        outside = document.get("outside_project") or footprint_report([])
        disk_extra = 0
    if metrics is None:
        remaining = {row["pid"] for row in [*kept, *(result.get("unresolved", []) if stop else candidates)]}
        disk_baseline = document["baseline"]["metrics"].get("disk_bytes", 0)
        point = capture_point(owned_pids=sorted(remaining), disk_bytes=disk_baseline + (disk_extra or 0))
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


def _session_documents(root: Path):
    for path in (root / ".trace" / "sessions").glob("*.json"):
        if "." in path.stem:
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            document = read_session(root, raw["session_id"])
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
    rows = list_processes()
    caller, aliases, _ = cli_identity(root, None, rows)
    protected_sessions = {value for value in (exclude, caller, *aliases, env_id()) if value}
    for path, candidate in _session_documents(root):
        identifier = candidate["session_id"]
        anchor = candidate.get("host_anchor")
        started = parse_stamp(candidate.get("started_at"))
        if (candidate.get("ended_at") or identifier in protected_sessions or not isinstance(anchor, dict)
                or not started or not end or started >= end):
            continue
        try:
            with exclusive_lock(path):
                current = read_session(root, identifier)
                if current.get("ended_at") or current.get("host_anchor") != anchor:
                    continue
                rows = list_processes()
                identities = [anchor, anchor.get("parent")]
                alive = any(isinstance(identity, dict) and any(
                    anchor_matches(row, identity, check_group=False) and not row.state.startswith("Z")
                    for row in rows
                ) for identity in identities)
                if not rows or alive:
                    continue
                tokens, samples = read_host_session({}, root, current.get("agent", "unknown"), identifier)
                _close_session(root, session_id=identifier, ended_at=cutoff, tokens=tokens,
                               transcript_samples=samples, stop=False,
                               late_close_reason="The agent did not finish the Trace session")
        except (KeyError, OSError, TypeError, ValueError, SchemaError):
            continue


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
