"""Cheap session baseline and end-of-session health report. No sampler daemon."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .footprint import (
    default_cache_dirs,
    diff_footprint,
    read_caches,
    snapshot_scratch,
)
from .session_contract import (
    close_record,
    new_session,
    read_session,
    utc_now,
    workloads_file,
    write_session,
)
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


def open_session(
    project_root: Path | str,
    *,
    session_id: str,
    project_id: str,
    agent: str = "unknown",
    metrics: dict[str, Any] | None = None,
    outside: dict[str, Any] | None = None,
    measure_footprint: bool = True,
) -> dict[str, Any]:
    root = Path(project_root).expanduser()
    point = metrics if metrics is not None else capture_point(include_host_counts=measure_footprint)
    mark = {"caches": {}, "scratch": {}}
    if measure_footprint:
        mark = {"caches": read_caches(default_cache_dirs()), "scratch": snapshot_scratch()}
        if outside is None:
            outside = diff_footprint(mark["caches"], mark["caches"], mark["scratch"], mark["scratch"])
            outside["bytes"] = 0
    document = new_session(
        session_id=session_id,
        project_id=project_id,
        project_root=str(root),
        agent=agent,
        metrics=point,
        outside=outside,
    )
    document["footprint_mark"] = mark
    write_session(root, document)
    return document


def close_session(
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
) -> dict[str, Any]:
    root = Path(project_root).expanduser()
    document = read_session(root, session_id)
    owned = _load_owned(root, session_id)
    stopped: list[dict] = []
    kept: list[dict] = []
    if stop and owned:
        result = stop_session_workloads(
            owned,
            project_root=str(root),
            session_started_at=str(document.get("started_at") or ""),
            keep_kinds=_keep_kinds(root),
            live=live,
        )
        stopped = result["stopped"]
        kept = result["kept"]
    mark = document.get("footprint_mark") if isinstance(document.get("footprint_mark"), dict) else {}
    if measure_footprint:
        before_caches = {key: value for key, value in (mark.get("caches") or {}).items()}
        before_scratch = {key: int(value) for key, value in (mark.get("scratch") or {}).items()}
        after_caches = read_caches(default_cache_dirs())
        after_scratch = snapshot_scratch()
        outside = diff_footprint(before_caches, after_caches, before_scratch, after_scratch)
        disk_extra = outside["bytes"] or 0
    else:
        outside = document.get("outside_project") or {"bytes": 0, "lower_bound": False, "parts": []}
        disk_extra = 0
    if metrics is None:
        point = capture_point(disk_bytes=disk_extra, include_host_counts=True)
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
        captured_at=utc_now(),
        setup_before=setup_before,
        setup_after=setup_after,
        tokens=tokens,
        outside=outside,
        stopped=stopped,
        kept=kept,
        leftover_detail=detail,
    )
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
