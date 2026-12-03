"""Process facts and ownership checks for session workloads."""

from __future__ import annotations

import ctypes as c
import os
import signal
import subprocess
import sys
from pathlib import Path
import time
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache
from typing import Callable

from .core import STOP_GRACE_SECONDS
from .session import parse_stamp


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
    keep_requested: bool = False
    keep_reason: str = ""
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


def _under(cwd: str, root: str) -> bool:
    if not cwd or not root:
        return False
    try:
        child = os.path.realpath(cwd)
        base = os.path.realpath(root)
    except OSError:
        return False
    return child == base or child.startswith(base + os.sep)


_TRACE_ENTRYPOINTS = ("/.trace/hooks/", "/.trace/bin/", "/trace_runtime/scripts/", "/plugins/trace/hooks/")


def _trace_process(row: ProcessFact) -> bool:
    """Recognize Trace's own adapters, workers and CLI by their install paths (ps argv may hold spaces)."""
    first = row.command.split(None, 1)[0] if row.command else ""
    if os.path.basename(first) in {"agy", "antigravity", "cursor-agent", "codex", "claude", "windsurf", "gh"}:
        return False
    return any(marker in row.command for marker in _TRACE_ENTRYPOINTS)


_HOST_ROOTS: tuple[str, ...] | None = None


def _host_roots() -> tuple[str, ...]:
    """Host config and app bundle roots, read from the install manifest's host profiles."""
    global _HOST_ROOTS
    if _HOST_ROOTS is None:
        try:
            from .host_profiles import load_host_profiles
            profiles = load_host_profiles().values()
        except (OSError, ValueError, KeyError):
            profiles = []
        home = str(Path.home())
        roots = {f"{home}/{folder.strip('/')}/" for profile in profiles for folder in profile.get("dirs", ())}
        roots |= {f"/{app.strip('/')}/" for profile in profiles for app in profile.get("apps", ())}
        _HOST_ROOTS = tuple(sorted(roots))
    return _HOST_ROOTS


def _host_infrastructure(row: ProcessFact) -> bool:
    """A coding host's own helpers (notifiers, plugin servers) run from the host's config or app bundle.

    They belong to the host, not to the session's work, so they are never stop candidates."""
    executable = row.command.split(" --", 1)[0]
    return any(root in executable for root in _host_roots())


_START_SKEW = __import__("datetime").timedelta(seconds=2)


def _started_on_or_after(started_at: str, session_started_at: str) -> bool:
    if not session_started_at:
        return True
    left = parse_stamp(started_at)
    right = parse_stamp(session_started_at)
    if left is not None and right is not None:
        # `ps` start times are derived from boot time plus ticks and can read up
        # to about a second early on Linux; allow that skew. Pre-existing
        # processes are still excluded by the session-start baseline keys.
        return left.replace(microsecond=0) >= right.replace(microsecond=0) - _START_SKEW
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


def plan_stops(
    owned: list[ProcessFact],
    live: list[ProcessFact],
    *,
    project_root: str,
    session_started_at: str = "",
    session_ended_at: str | None = None,
    keep_pids: set[int] | None = None,
    keep_kinds: set[str] | None = None,
    baseline: list[ProcessFact] | None = None,
    attributable: set[int] | None = None,
    host_descendants: set[int] | None = None,
    protected: set[int] | None = None,
    exclude_baseline_notes: bool = False,
    allow_detached: bool = True,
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
    def in_window(row):
        return (_started_on_or_after(row.started_at, session_started_at)
                and (not session_ended_at or _started_on_or_after(session_ended_at, row.started_at)))

    noted = {
        expected.pid: expected for expected in owned
        if expected.pid in by_pid and expected.pid not in protected
        and identity_matches(by_pid[expected.pid], expected)
    }
    matched = {pid: row for pid, row in noted.items()
               if not exclude_baseline_notes or (pid, row.started_at) not in (baseline_keys or set())}
    provenance = {
        row.pid for row in live
        if row.pid not in protected
        and baseline_keys is not None and (row.pid, row.started_at) not in baseline_keys
        and session_started_at and in_window(row)
        and not row.state.startswith("Z") and _under(row.cwd, project_root)
        and (attributable is None or row.pid in attributable or row.ppid == 1 and allow_detached)
    }
    # Propagate the harness-provided kind and keep decision to the workload's tree/group.
    owned_ids = {
        pid for pid in descendants(live, provenance)
        if pid not in protected and not by_pid[pid].state.startswith("Z") and in_window(by_pid[pid])
        and (pid, by_pid[pid].started_at) not in baseline_keys
    }
    kept_ids = set()
    kinds = {}
    for pid, expected in matched.items():
        members = {member for member in descendants(live, {pid}) if member not in protected
                   and _started_on_or_after(by_pid[member].started_at, expected.started_at)
                   and (not session_ended_at or _started_on_or_after(session_ended_at, by_pid[member].started_at))}
        for row in live:
            if (row.pid not in protected and expected.pgid == pid and row.pgid == expected.pgid
                    and _started_on_or_after(row.started_at, expected.started_at)
                    and (not session_ended_at or _started_on_or_after(session_ended_at, row.started_at))
                    and (baseline_keys is None or (row.pid, row.started_at) not in baseline_keys)):
                members.add(row.pid)
        owned_ids.update(members)
        kinds.update(dict.fromkeys(members, expected.kind))
        if expected.keep_requested or pid in keep_pids or expected.kind.strip().lower() in keep_kinds:
            kept_ids.update(members)
    # A keep request noted where the process table was unreadable (a sandboxed agent shell)
    # names only a pid; it may keep that pid's session-owned tree, never stop anything.
    intents = {expected.pid: expected for expected in owned
               if expected.keep_requested and not expected.verified and expected.pid in owned_ids
               and (not expected.cwd or not by_pid[expected.pid].cwd
                    or os.path.realpath(expected.cwd) == os.path.realpath(by_pid[expected.pid].cwd))}
    for pid in intents:
        kept_ids.update(member for member in descendants(live, {pid}) if member in owned_ids)
    # Stopping a launcher (for example a package-runner parent) can take its kept child
    # down with it, so a kept process also keeps its session-owned ancestors.
    for pid in list(kept_ids):
        parent = by_pid.get(by_pid[pid].ppid) if pid in by_pid else None
        while parent and parent.pid in owned_ids and parent.pid not in kept_ids:
            kept_ids.add(parent.pid)
            parent = by_pid.get(parent.ppid)
    candidates: list[ProcessFact] = []
    if session_started_at:
        for row in live:
            if row.pid in owned_ids or row.pid in protected:
                continue
            new_project_cwd = in_window(row) and _under(row.cwd, project_root)
            linked = row.pid in (host_descendants or set()) or new_project_cwd
            new = (row.pid, row.started_at) not in (baseline_keys or set())
            if not row.state.startswith("Z") and (row.pid in noted or new and linked):
                candidates.append(row)
    to_stop: list[ProcessFact] = []
    kept: list[ProcessFact] = []
    for row in live:
        if row.pid not in owned_ids:
            continue
        note = matched.get(row.pid) or intents.get(row.pid)
        row = replace(row, kind=kinds.get(row.pid, row.kind), command=(note.command or row.command) if note else row.command,
                      keep_requested=bool(note and note.keep_requested),
                      keep_reason=note.keep_reason if note else "")
        kind = (row.kind or "process").strip().lower()
        if row.pid in kept_ids or row.pid in keep_pids or kind in keep_kinds:
            kept.append(row)
            continue
        to_stop.append(row)
    return to_stop, kept, candidates


def candidate_record(row: ProcessFact, *, project_root: str, baseline_known: bool,
                     host_link: bool = False, note_link: bool = False) -> dict:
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
            "Matched a workload note. Ownership needs review." if note_link else
            f"Descends from the session host; {where}. Ownership needs review." if host_link else
            f"Started during the session; {why}; {where}. Ownership needs review."
        ),
    }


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
    session_ended_at: str | None = None,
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
    allow_detached: bool = True,
) -> dict:
    table = list_processes() if live is None else list(live)
    self_pid = os.getpid()
    protected = descendants(table, {self_pid})
    trace_entrypoints = {row.pid for row in table if _trace_process(row)}
    if trace_entrypoints:
        protected.update(descendants(table, trace_entrypoints))
    # Only the host helper itself: an IDE's agent terminals descend from its app bundle.
    protected.update(row.pid for row in table if _host_infrastructure(row))
    by_pid = {row.pid: row for row in table}
    # Our callers (and siblings in our helper process group) are never candidates or stops.
    parent = by_pid.get(self_pid)
    while parent and parent.ppid not in protected:
        protected.add(parent.ppid)
        parent = by_pid.get(parent.ppid)
    protected.update(row.pid for row in table if row.pgid == os.getpgrp())
    attributable = set() if require_host_link else None
    host_descendants: set[int] = set()
    if host_anchor:
        anchor = by_pid.get(host_anchor.get("pid"))
        if anchor and anchor_matches(anchor, host_anchor):
            host_descendants = descendants(table, {anchor.pid}) - {anchor.pid}
            # An enclosing process-group leader may also parent other sessions.
            # A different group needs a note or proof through an owned parent.
            attributable = {pid for pid in host_descendants if by_pid[pid].pgid == anchor.pgid}
            ancestor = anchor
            while ancestor:
                protected.add(ancestor.pid)
                if ancestor.ppid in protected:
                    break
                ancestor = by_pid.get(ancestor.ppid)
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
        session_ended_at=session_ended_at,
        keep_pids=keep_pids,
        keep_kinds=keep_kinds,
        baseline=baseline,
        attributable=attributable,
        host_descendants=host_descendants,
        protected=protected,
        exclude_baseline_notes=exclude_baseline_notes,
        allow_detached=allow_detached,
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
    noted_ids = {row.pid for row in owned if row.pid in by_pid and identity_matches(by_pid[row.pid], row)}
    return {
        "unresolved": [dict(candidate_record(row, project_root=project_root, baseline_known=baseline is not None),
                            evidence="Linked to this session. Trace could not confirm a stop.")
                       for row in to_stop if row.pid not in stopped_ids and row.pid in remaining
                       and not remaining[row.pid].state.startswith("Z")
                       and identity_matches(remaining[row.pid], row)],
        "stopped": stopped,
        "kept": [
            {
                "outcome": "kept_requested" if row.keep_requested else "kept_always",
                "pid": row.pid,
                "command": row.command,
                "cwd": row.cwd,
                "started_at": row.started_at,
                "identity": row.identity(),
                **({"reason": row.keep_reason} if row.keep_requested and row.keep_reason else {}),
            }
            for row in kept
        ],
        "candidates": [
            candidate_record(row, project_root=project_root, baseline_known=baseline is not None,
                             host_link=row.pid in host_descendants, note_link=row.pid in noted_ids)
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
