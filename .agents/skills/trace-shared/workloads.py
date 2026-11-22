"""Process facts and ownership checks for session workloads."""

from __future__ import annotations

import ctypes as c
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache
from typing import Callable

from .session import parse_stamp, STOP_GRACE_SECONDS


# Stop session-owned workloads by process tree, process group, and provenance.

@dataclass(frozen=True)
class ProcessFact:
    pid: int
    ppid: int
    pgid: int
    started_at: str
    cwd: str
    command: str
    kind: str = "process"
    state: str = ""
    birth: int | None = None

    def identity(self) -> dict:
        return {
            "kind": self.kind or "process",
            "id": str(self.pid),
            "started_at": self.started_at,
            "executable": _executable(self.command),
            "name": self.command[:200],
        }


def _executable(command: str) -> str:
    part = (command or "").strip().split(" ", 1)[0]
    if part.startswith("/"):
        return part
    return part or "/unknown"


def _under(cwd: str, root: str) -> bool:
    if not cwd or not root:
        return False
    try:
        child = os.path.realpath(cwd)
        base = os.path.realpath(root)
    except OSError:
        return False
    return child == base or child.startswith(base + os.sep)


def _started_on_or_after(started_at: str, session_started_at: str) -> bool:
    if not session_started_at:
        return True
    left = parse_stamp(started_at)
    right = parse_stamp(session_started_at)
    if left is not None and right is not None:
        return left >= right
    return str(started_at) >= str(session_started_at)


def _baseline_keys(baseline: list[ProcessFact] | None) -> set[tuple[int, str]] | None:
    if baseline is None:
        return None
    return {(row.pid, str(row.started_at)) for row in baseline}


def identity_matches(live: ProcessFact, expected: ProcessFact) -> bool:
    """Require the same pid, start time and pgid, plus cwd when both readings have it."""
    if live.pid != expected.pid or live.pid <= 1 or live.pgid != expected.pgid or live.pgid <= 0:
        return False
    if not expected.started_at or live.started_at != expected.started_at:
        return False
    if expected.cwd and live.cwd:
        if os.path.realpath(expected.cwd) != os.path.realpath(live.cwd):
            return False
    if expected.birth is not None and live.birth != expected.birth:
        return False
    return True


def descendants(rows: list[ProcessFact], parents: set[int]) -> set[int]:
    children: dict[int, list[int]] = {}
    for row in rows:
        children.setdefault(row.ppid, []).append(row.pid)
    found = set(parents)
    pending = list(parents)
    while pending:
        for pid in children.get(pending.pop(), []):
            if pid not in found:
                found.add(pid)
                pending.append(pid)
    return found


def system_daemon(row: ProcessFact, live: dict[int, ProcessFact]) -> bool:
    if row.ppid != 1 or sys.platform not in {"darwin", "linux"}:
        return False
    if 1 not in live:
        return False
    executable = _executable(row.command)
    if sys.platform == "linux":
        try:
            executable = os.readlink(f"/proc/{row.pid}/exe")
        except OSError:
            pass
    platform_roots = ("/System", "/usr/libexec", "/usr/sbin", "/sbin") if sys.platform == "darwin" else (
        "/usr/lib", "/usr/libexec", "/usr/sbin", "/sbin",
    )
    return any(_under(executable, root) for root in platform_roots)


def plan_stops(
    owned: list[ProcessFact],
    live: list[ProcessFact],
    *,
    project_root: str,
    session_started_at: str = "",
    keep_pids: set[int] | None = None,
    keep_kinds: set[str] | None = None,
    baseline: list[ProcessFact] | None = None,
    attributable: set[int] | None = None,
    protected: set[int] | None = None,
    exclude_baseline_notes: bool = False,
) -> tuple[list[ProcessFact], list[ProcessFact], list[ProcessFact]]:
    """Return (to_stop, kept, candidates).

    Noted tree and group members are owned. A process is also owned when
    ``baseline`` was recorded, the process is absent from it, it started on
    or after the session, and its cwd is under the project. Other processes
    that started during the session are candidates and are not stopped.
    """
    keep_pids = keep_pids or set()
    keep_kinds = {kind.strip().lower() for kind in (keep_kinds or set()) if kind.strip()}
    by_pid = {row.pid: row for row in live}
    protected = {1, *(protected or set())}
    baseline_keys = _baseline_keys(baseline)
    matched = {
        expected.pid: expected for expected in owned
        if expected.pid in by_pid and expected.pid not in protected
        and (not exclude_baseline_notes or (expected.pid, expected.started_at) not in (baseline_keys or set()))
        and identity_matches(by_pid[expected.pid], expected)
    }
    provenance = {
        row.pid for row in live
        if row.pid not in protected
        and baseline_keys is not None and (row.pid, row.started_at) not in baseline_keys
        and session_started_at and _started_on_or_after(row.started_at, session_started_at)
        and not row.state.startswith("Z") and _under(row.cwd, project_root)
        and (attributable is None or row.pid in attributable)
    }
    # Propagate the harness-provided kind and keep decision to the workload's tree/group.
    owned_ids = set(provenance)
    kept_ids = set()
    kinds = {}
    for pid, expected in matched.items():
        members = {member for member in descendants(live, {pid}) if member not in protected
                   and _started_on_or_after(by_pid[member].started_at, expected.started_at)}
        for row in live:
            if (row.pid not in protected and expected.pgid == pid and row.pgid == expected.pgid
                    and _started_on_or_after(row.started_at, expected.started_at)
                    and (baseline_keys is None or (row.pid, row.started_at) not in baseline_keys)):
                members.add(row.pid)
        owned_ids.update(members)
        kinds.update(dict.fromkeys(members, expected.kind))
        if pid in keep_pids or expected.kind.strip().lower() in keep_kinds:
            kept_ids.update(members)
    candidates: list[ProcessFact] = []
    if session_started_at:
        for row in live:
            if row.pid in owned_ids or row.pid in protected:
                continue
            if not _started_on_or_after(row.started_at, session_started_at):
                continue
            if baseline_keys is not None and (row.pid, str(row.started_at)) in baseline_keys:
                continue
            if row.cwd and not row.state.startswith("Z") and not system_daemon(row, by_pid):
                candidates.append(row)
    to_stop: list[ProcessFact] = []
    kept: list[ProcessFact] = []
    for row in live:
        if row.pid not in owned_ids:
            continue
        note = matched.get(row.pid)
        row = replace(row, kind=kinds.get(row.pid, row.kind), command=(note.command or row.command) if note else row.command)
        kind = (row.kind or "process").strip().lower()
        if row.pid in kept_ids or row.pid in keep_pids or kind in keep_kinds:
            kept.append(row)
            continue
        to_stop.append(row)
    return to_stop, kept, candidates


def candidate_record(row: ProcessFact, *, project_root: str, baseline_known: bool) -> dict:
    """Evidence for a process that was not stopped."""
    why = (
        "not in the session-start process baseline"
        if baseline_known
        else "no session-start process baseline was recorded"
    )
    if not row.cwd:
        where = "cwd could not be read"
    elif _under(row.cwd, project_root):
        where = "cwd is under the project, but ownership was not proven"
    else:
        where = "cwd is outside the project"
    return {
        "outcome": "candidate",
        "pid": row.pid,
        "ppid": row.ppid,
        "pgid": row.pgid,
        "command": row.command,
        "cwd": row.cwd,
        "started_at": row.started_at,
        "identity": row.identity(),
        "evidence": (
            f"Started on or after the session start; {why}; {where}. Not stopped."
        ),
    }


def _process_cwd(pid: int) -> str:
    return _cwds([pid]).get(pid, "")


def _cwds(pids: list[int]) -> dict[int, str]:
    found: dict[int, str] = {}
    remaining: list[int] = []
    if sys.platform == "linux":
        for pid in pids:
            try:
                found[pid] = os.readlink(f"/proc/{pid}/cwd")
            except OSError:
                pass
        return found
    if sys.platform != "darwin":
        return found

    return process_cwds(pids)

def list_processes(*, timeout: float = 3.0) -> list[ProcessFact]:
    """Point reading of the process table. cwd is filled for callers that need it."""
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,pgid=,state=,lstart=,command="],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError):
        if sys.platform == "darwin":

            return [ProcessFact(**row) for row in process_rows()]
        return []
    rows: list[ProcessFact] = []
    for line in out.splitlines():
        text = line.strip()
        if not text:
            continue
        parts = text.split(None, 4)
        if len(parts) < 5:
            continue
        pid_s, ppid_s, pgid_s, state, rest = parts
        # lstart is "Dow Mon dd hh:mm:ss yyyy" then the command.
        stamp_and_cmd = rest.split(None, 5)
        if len(stamp_and_cmd) < 6:
            continue
        started = " ".join(stamp_and_cmd[:5])
        command = stamp_and_cmd[5]
        try:
            rows.append(
                ProcessFact(
                    pid=int(pid_s),
                    ppid=int(ppid_s),
                    pgid=int(pgid_s),
                    started_at=started,
                    cwd="",
                    command=command,
                    state=state,
                )
            )
        except ValueError:
            continue
    return rows


def hydrate_cwd(rows: list[ProcessFact], pids: set[int]) -> list[ProcessFact]:
    need = [row.pid for row in rows if row.pid in pids and not row.cwd]
    found = _cwds(need) if need else {}
    hydrated: list[ProcessFact] = []
    for row in rows:
        if row.pid in pids and not row.cwd:
            hydrated.append(replace(row, cwd=found.get(row.pid, "")))
        else:
            hydrated.append(row)
    return hydrated


SignalFn = Callable[[int, int], None]


def _default_signal(pid: int, sig: int) -> None:
    os.kill(pid, sig)


def _signal_group(pgid: int, sig: int) -> None:
    os.killpg(pgid, sig)


def stop_planned(
    planned: list[ProcessFact],
    live: list[ProcessFact],
    *,
    recheck: Callable[[], list[ProcessFact]] | None = None,
    signal_one: SignalFn = _default_signal,
    signal_group: Callable[[int, int], None] = _signal_group,
    wait_s: float = STOP_GRACE_SECONDS,
) -> list[dict]:
    """Signal planned processes after a fresh identity check. Returns stop records."""
    if not planned:
        return []
    lookup = recheck or (lambda: live)
    current = {row.pid: row for row in lookup()}
    confirmed: list[ProcessFact] = []
    for row in planned:
        fresh = current.get(row.pid)
        if fresh is not None and not fresh.state.startswith("Z") and identity_matches(fresh, row):
            confirmed.append(replace(fresh, cwd=row.cwd, command=row.command, kind=row.kind))
    planned_ids = {row.pid for row in confirmed}
    by_group: dict[int, list[ProcessFact]] = {}
    for row in confirmed:
        by_group.setdefault(row.pgid, []).append(row)
    live_rows = list(current.values())
    signaled: set[int] = set()
    for pgid, members in by_group.items():
        if pgid <= 0 or pgid == os.getpgrp():
            continue
        group_members = [row for row in live_rows if row.pgid == pgid]
        group_is_ours = bool(group_members) and all(row.pid in planned_ids for row in group_members)
        if not group_is_ours:
            continue
        try:
            signal_group(pgid, signal.SIGTERM)
            signaled.update(row.pid for row in members)
        except OSError:
            pass
    for row in confirmed:
        if row.pid in signaled:
            continue
        try:
            signal_one(row.pid, signal.SIGTERM)
            signaled.add(row.pid)
        except OSError:
            pass
    if wait_s and signaled:
        time.sleep(wait_s)
    after = {row.pid: row for row in lookup()}
    records: list[dict] = []
    for row in confirmed:
        if row.pid not in signaled:
            continue
        still = after.get(row.pid)
        if still is not None and not still.state.startswith("Z") and identity_matches(still, row):
            try:
                signal_one(row.pid, signal.SIGKILL)
            except OSError:
                continue
        records.append(
            {
                "outcome": "stopped_default",
                "pid": row.pid,
                "ppid": row.ppid,
                "pgid": row.pgid,
                "command": row.command,
                "cwd": row.cwd,
                "started_at": row.started_at,
                "identity": row.identity(),
            }
        )
    return records


def stop_session_workloads(
    owned: list[ProcessFact],
    *,
    project_root: str,
    session_started_at: str = "",
    keep_pids: set[int] | None = None,
    keep_kinds: set[str] | None = None,
    baseline: list[ProcessFact] | None = None,
    live: list[ProcessFact] | None = None,
    recheck: Callable[[], list[ProcessFact]] | None = None,
    signal_one: SignalFn | None = None,
    signal_group: Callable[[int, int], None] | None = None,
    host_anchor: dict | None = None,
    require_host_link: bool = False,
    exclude_baseline_notes: bool = False,
) -> dict:
    table = list_processes() if live is None else list(live)
    self_pid = os.getpid()
    protected = descendants(table, {self_pid})
    by_pid = {row.pid: row for row in table}
    # Our callers (and siblings in our helper process group) are never candidates or stops.
    parent = by_pid.get(self_pid)
    while parent and parent.ppid not in protected:
        protected.add(parent.ppid)
        parent = by_pid.get(parent.ppid)
    protected.update(row.pid for row in table if row.pgid == os.getpgrp())
    attributable = set() if require_host_link else None
    if host_anchor:
        anchor = by_pid.get(host_anchor.get("pid"))
        if anchor and anchor.started_at == host_anchor.get("started_at") and anchor.pgid == host_anchor.get("pgid") and (
                host_anchor.get("birth") is None or anchor.birth == host_anchor["birth"]):
            attributable = descendants(table, {anchor.pid}) - {anchor.pid}
            # Concurrent host sessions may share a parent. Require a per-session
            # process boundary or a note before acting on processes in another group.
            attributable = {pid for pid in attributable if by_pid[pid].pgid == anchor.pgid}
    if live is None:
        keys = _baseline_keys(baseline)
        interesting = {row.pid for row in owned}
        for row in table:
            if row.pid in protected:
                continue
            if keys is not None and (row.pid, str(row.started_at)) in keys:
                continue
            if session_started_at and _started_on_or_after(row.started_at, session_started_at):
                interesting.add(row.pid)
        table = hydrate_cwd(table, interesting)
    to_stop, kept, candidates = plan_stops(
        owned,
        table,
        project_root=project_root,
        session_started_at=session_started_at,
        keep_pids=keep_pids,
        keep_kinds=keep_kinds,
        baseline=baseline,
        attributable=attributable,
        protected=protected,
        exclude_baseline_notes=exclude_baseline_notes,
    )
    kwargs = {}
    if signal_one is not None:
        kwargs["signal_one"] = signal_one
    if signal_group is not None:
        kwargs["signal_group"] = signal_group
    if recheck is None and (live is None or signal_one is None and signal_group is None):
        recheck = list_processes
    stopped = stop_planned(to_stop, table, recheck=recheck, **kwargs)
    stopped_ids = {row["pid"] for row in stopped}
    remaining = {row.pid: row for row in recheck()} if recheck is not None and to_stop else {}
    return {
        "unresolved": [dict(candidate_record(row, project_root=project_root, baseline_known=baseline is not None),
                            evidence="Linked to this session. Trace could not confirm a stop.")
                       for row in to_stop if row.pid not in stopped_ids and row.pid in remaining
                       and not remaining[row.pid].state.startswith("Z")
                       and identity_matches(remaining[row.pid], row)],
        "stopped": stopped,
        "kept": [
            {
                "outcome": "kept_always",
                "pid": row.pid,
                "command": row.command,
                "cwd": row.cwd,
                "started_at": row.started_at,
                "identity": row.identity(),
            }
            for row in kept
        ],
        "candidates": [
            candidate_record(row, project_root=project_root, baseline_known=baseline is not None)
            for row in candidates
            if row.pid not in protected
        ],
    }


# Read macOS process facts via libproc when ps/lsof are unavailable.

# Layouts from the macOS SDK's <sys/proc_info.h> (64-bit Darwin).
PROC_PIDTBSDINFO = 3
PROC_PIDVNODEPATHINFO = 9
SZOMB = 5
MAXCOMLEN = 16
MAXPATHLEN = 1024


class BSDInfo(c.Structure):
    _fields_ = [
        ("flags", c.c_uint32), ("status", c.c_uint32), ("exit_status", c.c_uint32),
        ("pid", c.c_uint32), ("ppid", c.c_uint32), ("uids_gids_reserved", c.c_uint32 * 7),
        ("comm", c.c_char * MAXCOMLEN), ("name", c.c_char * (2 * MAXCOMLEN)),
        ("nfiles", c.c_uint32), ("pgid", c.c_uint32), ("jobc", c.c_uint32),
        ("tty_device", c.c_uint32), ("tty_group", c.c_uint32), ("nice", c.c_int32),
        ("start_seconds", c.c_uint64), ("start_microseconds", c.c_uint64),
    ]


class VnodeInfoPath(c.Structure):
    _fields_ = [
        ("device", c.c_uint32), ("mode", c.c_uint16), ("nlink", c.c_uint16),
        ("inode", c.c_uint64), ("uid", c.c_uint32), ("gid", c.c_uint32),
        ("times_size_blocks", c.c_int64 * 10), ("blocksize_flags_gen_rdev", c.c_uint32 * 4),
        ("reserved", c.c_int64 * 2), ("type_pad_fsid", c.c_int32 * 4),
        ("path", c.c_char * MAXPATHLEN),
    ]


@lru_cache(maxsize=1)
def _libproc():
    lib = c.CDLL("/usr/lib/libproc.dylib")
    lib.proc_listallpids.argtypes = [c.c_void_p, c.c_int]
    lib.proc_pidpath.argtypes = [c.c_int, c.c_void_p, c.c_uint32]
    lib.proc_pidinfo.argtypes = [c.c_int, c.c_int, c.c_uint64, c.c_void_p, c.c_int]
    return lib


def process_rows() -> list[dict]:
    lib = _libproc()
    count = lib.proc_listallpids(None, 0)
    if count <= 0:
        return []
    pids = (c.c_int * (count * 2))()
    count = lib.proc_listallpids(pids, c.sizeof(pids))
    rows = []
    for pid in pids[:max(count, 0)]:
        info = BSDInfo()
        if pid <= 0 or lib.proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, c.byref(info), c.sizeof(info)) != c.sizeof(info):
            continue
        path = c.create_string_buffer(4 * MAXPATHLEN)
        executable = os.fsdecode(path.value) if lib.proc_pidpath(pid, path, c.sizeof(path)) > 0 else os.fsdecode(info.comm)
        date = datetime.fromtimestamp(info.start_seconds)
        rows.append({"pid": pid, "ppid": info.ppid, "pgid": info.pgid,
                     "started_at": f"{date:%a %b} {date.day} {date:%H:%M:%S %Y}",
                     "command": executable, "cwd": "", "state": "Z" if info.status == SZOMB else "",
                     "birth": info.start_seconds * 1_000_000 + info.start_microseconds})
    return rows


def process_cwds(pids: list[int]) -> dict[int, str]:
    lib = _libproc()
    found = {}
    for pid in pids:
        paths = (VnodeInfoPath * 2)()
        if lib.proc_pidinfo(pid, PROC_PIDVNODEPATHINFO, 0, paths, c.sizeof(paths)) == c.sizeof(paths) and paths[0].path:
            found[pid] = os.fsdecode(paths[0].path)
    return found
