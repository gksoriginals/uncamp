"""Process facts, identity checks and clean stops for noted workloads."""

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

from .core import STOP_GRACE_SECONDS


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
    verified: bool = True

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


def executable_path(pid: int, command: str = "") -> str:
    """The live process's absolute executable; `ps` shows only argv[0] for PATH-launched commands."""
    try:
        if sys.platform == "darwin":
            buffer = c.create_string_buffer(4 * MAXPATHLEN)
            if _libproc().proc_pidpath(pid, buffer, c.sizeof(buffer)) > 0:
                return os.fsdecode(buffer.value)
        else:
            return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        pass
    first = _executable(command)
    if first.startswith("/"):
        return first
    import shutil
    return shutil.which(first) or "/unknown"


def identity_matches(live: ProcessFact, expected: ProcessFact) -> bool:
    """Require the same pid, start time and pgid, plus cwd when both readings have it."""
    if live.pid != expected.pid or live.pid <= 1 or live.pgid != expected.pgid or live.pgid <= 0:
        return False
    if not expected.started_at or live.started_at != expected.started_at:
        return False
    if expected.cwd and live.cwd:
        if os.path.realpath(expected.cwd) != os.path.realpath(live.cwd):
            return False
    if expected.birth is not None and live.birth is not None and live.birth != expected.birth:
        return False
    return True


def anchor_matches(row: ProcessFact, anchor: dict, *, check_group: bool = True) -> bool:
    return (row.pid == anchor.get("pid") and row.started_at == anchor.get("started_at")
            and (not check_group or row.pgid == anchor.get("pgid"))
            and (anchor.get("birth") is None or row.birth == anchor["birth"]))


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


def _cwds(pids: list[int]) -> dict[int, str]:
    found: dict[int, str] = {}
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
    eligible = {row.pid: row for row in confirmed}

    def same_process(row: ProcessFact, fresh: ProcessFact | None) -> bool:
        return fresh is not None and not fresh.state.startswith("Z") and identity_matches(fresh, row)

    signaled: set[int] = set()
    for pgid in dict.fromkeys(row.pgid for row in confirmed):
        if pgid <= 0 or pgid == os.getpgrp():
            continue
        group_members = [row for row in lookup() if row.pgid == pgid]
        if not group_members or not all(
                row.pid in eligible and same_process(eligible[row.pid], row) for row in group_members):
            continue
        try:
            signal_group(pgid, signal.SIGTERM)
            signaled.update(row.pid for row in group_members)
        except OSError:
            pass
    for row in confirmed:
        if row.pid in signaled:
            continue
        fresh = next((state for state in lookup() if state.pid == row.pid), None)
        if not same_process(row, fresh):
            continue
        try:
            signal_one(row.pid, signal.SIGTERM)
            signaled.add(row.pid)
        except OSError:
            pass
    if wait_s and signaled:
        time.sleep(wait_s)
    records: list[dict] = []
    for row in confirmed:
        if row.pid not in signaled:
            continue
        still = next((state for state in lookup() if state.pid == row.pid), None)
        if same_process(row, still):
            try:
                signal_one(row.pid, signal.SIGKILL)
            except OSError:
                continue
        records.append(
            {
                "outcome": "stopped",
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
