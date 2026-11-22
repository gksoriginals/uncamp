"""Cheap session baseline and end-of-session health report. No sampler daemon.

Container and simulator counts are measurement probes for those session
dimensions: ``docker ps -q`` and ``xcrun simctl list devices booted`` count
whatever those tools report. They are not a list of names that count. Ports
have no probe, so that reading stays 0 instead of a guessed port list.
"""

from __future__ import annotations

import json
import sys
import time
import subprocess
from pathlib import Path
from typing import Any

from .footprint import (
    cache_paths_from_json,
    diff_footprint,
    measurement_cache_roots,
    merge_cache_paths,
    read_caches,
    snapshot_scratch,
    snapshot_tmp_baseline,
    default_tmp_dirs,
)
from .file_lock import exclusive_lock
from .project_root import trace_project_root
from .session_contract import (
    close_record,
    new_session,
    read_session,
    session_file,
    parse_stamp,
    utc_now,
    workloads_file,
    write_session,
)
from .thresholds import START_FOOTPRINT_BUDGET_SECONDS
from .usage import counts, token_report
from .workloads import ProcessFact, list_processes, stop_session_workloads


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
    cache_dirs: list[Path] | None = None,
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
    disk = disk_bytes
    if cache_dirs:
        measured = read_caches(cache_dirs)
        known = [value for value in measured.values() if value is not None]
        disk += sum(known)
    return {
        "processes": len(pids),
        "ports": 0,
        "containers": containers,
        "simulators": simulators,
        "memory_bytes": memory,
        "cpu_percent": cpu,
        "disk_bytes": disk,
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
            roots = merge_cache_paths(stored, cache_paths_from_json({"cache_paths": cache_paths}))
            existing = {path.resolve() for path in stored}
            added = [path for path in roots if path.resolve() not in existing]
            if added:
                previous["cache_paths"] = [str(path) for path in roots]
                previous.setdefault("footprint_mark", {}).setdefault("caches", {}).update(
                    read_caches(added, deadline=time.monotonic() + START_FOOTPRINT_BUDGET_SECONDS))
                previous.setdefault("late_cache_paths", []).extend(str(path) for path in added)
                write_session(root, previous)
        return previous
    captured_at = captured_at or utc_now()
    process_rows = list_processes() if process_rows is None else process_rows
    point = metrics if metrics is not None else capture_point(include_host_counts=measure_footprint)
    extra = cache_paths_from_json({"cache_paths": list(cache_paths or [])})
    platform = measurement_cache_roots() if platform_cache_roots is None else list(platform_cache_roots)
    scratch_roots = list(tmp_dirs) if tmp_dirs is not None else default_tmp_dirs()
    roots = merge_cache_paths(platform if measure_footprint else [], extra)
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
        caches = read_caches(roots, deadline=deadline)
        if metrics is None:
            document["baseline"]["metrics"]["disk_bytes"] = sum(size for size in caches.values() if size is not None)
        mark = {
            "caches": caches,
            "scratch": {},
            "tmp_baseline": snapshot_tmp_baseline(scratch_roots, budget_s=max(0, deadline - time.monotonic())),
        }
        if outside is None:
            outside = diff_footprint(mark["caches"], mark["caches"], mark["scratch"], mark["scratch"])
            outside["bytes"] = 0
            document["outside_project"] = outside
    elif tmp_dirs is None:
        scratch_roots = []
    document["footprint_mark"] = mark
    document["cache_paths"] = [str(path) for path in roots]
    document["tmp_dirs"] = [str(path) for path in scratch_roots]
    document["process_baseline"] = [
        {"pid": row.pid, "started_at": row.started_at} for row in process_rows
    ] if process_rows else None
    document["late_open"] = late_open
    document["host_anchor"] = host_anchor
    document["require_host_link"] = require_host_link
    if previous:
        document["previous_windows"] = [*previous.pop("previous_windows", []), {
            key: previous.get(key) for key in ("started_at", "ended_at", "health", "tokens", "stopped", "kept", "candidates")
        }]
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
    if document.get("ended_at"):
        incoming = counts(tokens)
        if incoming:
            document["tokens"] = token_report({**counts(document.get("tokens")), **incoming})
            write_session(root, document)
        return document
    owned = [row for identifier in dict.fromkeys([session_id, *(aliases or [])])
             for row in _load_owned(root, identifier)]
    stopped: list[dict] = []
    kept: list[dict] = []
    candidates: list[dict] = []
    result: dict = {}
    baseline = _baseline_facts(document.get("process_baseline"))
    cutoff = document["started_at"]
    if missing_start and host_anchor and provenance_started_at:
        # The host supplied duration, so ancestry and cwd can independently
        # link children even though the measurement window opened at teardown.
        cutoff, baseline = provenance_started_at, []
    if stop and not document.get("stop_phase"):
        result = stop_session_workloads(
            owned,
            project_root=str(root),
            session_started_at=cutoff,
            keep_kinds=_keep_kinds(root),
            baseline=baseline,
            exclude_baseline_notes=not document.get("late_open"),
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
    mark = document.get("footprint_mark") if isinstance(document.get("footprint_mark"), dict) else {}
    if measure_footprint:
        stored_caches = _path_list(document.get("cache_paths") if isinstance(document.get("cache_paths"), list) else [])
        extra = cache_paths_from_json({"cache_paths": list(cache_paths or [])})
        if platform_cache_roots is not None:
            platform = list(platform_cache_roots)
        elif stored_caches:
            platform = []
        else:
            platform = measurement_cache_roots()
        roots = merge_cache_paths(stored_caches, platform, extra)
        stored_tmp = _path_list(document.get("tmp_dirs") if isinstance(document.get("tmp_dirs"), list) else [])
        scratch_roots = list(tmp_dirs) if tmp_dirs is not None else (stored_tmp or default_tmp_dirs())
        before_caches = {key: value for key, value in (mark.get("caches") or {}).items()}
        before_scratch: dict[str, int | None] = {}
        for key, value in (mark.get("tmp_baseline") or {}).items():
            before_scratch[str(key)] = value if value is None else int(value)
        for key, value in (mark.get("scratch") or {}).items():
            before_scratch.setdefault(str(key), value if value is None else int(value))
        after_caches = read_caches(roots)
        after_scratch = snapshot_scratch(
            scratch_roots, session_started_at=str(document.get("started_at") or "")
        )
        outside = diff_footprint(before_caches, after_caches, before_scratch, after_scratch)
        disk_extra = outside["bytes"] or 0
    else:
        outside = document.get("outside_project") or {"bytes": 0, "lower_bound": False, "parts": []}
        disk_extra = 0
    if metrics is None:
        remaining = {row["pid"] for row in [*kept, *result.get("unresolved", [])]} if stop else set()
        disk_baseline = document["baseline"]["metrics"].get("disk_bytes", 0)
        point = capture_point(owned_pids=sorted(remaining), disk_bytes=disk_baseline + disk_extra,
                              include_host_counts=measure_footprint)
    else:
        point = dict(metrics)
        point["disk_bytes"] = int(point.get("disk_bytes") or 0) + int(disk_extra)
    detail = ""
    if stopped:
        detail = "; ".join(
            f"{row.get('command') or row.get('pid')} ({row.get('cwd') or ''})" for row in stopped
        )
    closed = close_record(
        document,
        metrics=point,
        captured_at=ended_at or utc_now(),
        setup_before=setup_before,
        setup_after=setup_after,
        tokens=tokens,
        outside=outside,
        stopped=stopped,
        kept=kept,
        candidates=candidates,
        leftover_detail=detail,
    )
    closed.pop("stop_phase", None)
    write_session(root, closed)
    return closed


def list_processes_for_note() -> list[dict]:
    return [
        {
            "pid": row.pid,
            "ppid": row.ppid,
            "pgid": row.pgid,
            "started_at": row.started_at,
            "command": row.command,
        }
        for row in list_processes()
    ]
