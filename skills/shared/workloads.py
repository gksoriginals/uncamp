"""Stop session-owned workloads by process tree, process group, and provenance.

A process is session-owned when it is in the noted tree or process group, or
when a session-start baseline was recorded and the process was not in it,
started on or after the session start, and its cwd is under the project.
Anything else that started during the session is a candidate with evidence.
It is not signaled.

Identity is pid + start time + cwd/command, rechecked immediately before a
signal. Keep-items stay. The process performing the stop is not signaled.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .session_contract import parse_stamp


@dataclass(frozen=True)
class ProcessFact:
    pid: int
    ppid: int
    pgid: int
    started_at: str
    cwd: str
    command: str
    kind: str = "process"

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
    """True only when pid, start time, and cwd/command still name the same process."""
    if live.pid != expected.pid or not live.pid:
        return False
    if str(live.started_at) != str(expected.started_at):
        return False
    if expected.cwd and live.cwd:
        if os.path.realpath(expected.cwd) != os.path.realpath(live.cwd):
            return False
    if expected.command and live.command:
        exp = expected.command.strip()
        got = live.command.strip()
        if exp not in got and got not in exp:
            return False
    return True


def plan_stops(
    owned: list[ProcessFact],
    live: list[ProcessFact],
    *,
    project_root: str,
    session_started_at: str = "",
    keep_pids: set[int] | None = None,
    keep_kinds: set[str] | None = None,
    baseline: list[ProcessFact] | None = None,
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
    matched: list[ProcessFact] = []
    for expected in owned:
        current = by_pid.get(expected.pid)
        if current is not None and identity_matches(current, expected):
            matched.append(current)
    owned_ids = {row.pid for row in matched}
    changed = True
    while changed:
        changed = False
        for row in live:
            if row.pid not in owned_ids and row.ppid in owned_ids:
                owned_ids.add(row.pid)
                changed = True
    groups = {row.pgid for row in matched if row.pgid > 0}
    for row in live:
        if row.pid in owned_ids or row.pgid not in groups:
            continue
        if _started_on_or_after(row.started_at, session_started_at) or _under(row.cwd, project_root):
            owned_ids.add(row.pid)
    baseline_keys = _baseline_keys(baseline)
    candidates: list[ProcessFact] = []
    if session_started_at:
        for row in live:
            if row.pid in owned_ids:
                continue
            if not _started_on_or_after(row.started_at, session_started_at):
                continue
            if baseline_keys is not None and (row.pid, str(row.started_at)) in baseline_keys:
                continue
            if baseline_keys is not None and _under(row.cwd, project_root):
                owned_ids.add(row.pid)
                continue
            candidates.append(row)
    to_stop: list[ProcessFact] = []
    kept: list[ProcessFact] = []
    for row in live:
        if row.pid not in owned_ids:
            continue
        kind = (row.kind or "process").strip().lower()
        if row.pid in keep_pids or kind in keep_kinds:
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
    for pid in pids:
        proc = Path(f"/proc/{pid}/cwd")
        try:
            if proc.exists():
                found[pid] = os.path.realpath(proc)
                continue
        except OSError:
            pass
        remaining.append(pid)
    for start in range(0, len(remaining), 80):
        chunk = remaining[start : start + 80]
        if not chunk:
            continue
        try:
            out = subprocess.check_output(
                ["lsof", "-a", "-p", ",".join(str(pid) for pid in chunk), "-d", "cwd", "-Fn"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        current: int | None = None
        for line in out.splitlines():
            if line.startswith("p") and line[1:].isdigit():
                current = int(line[1:])
            elif line.startswith("n") and current is not None:
                found[current] = line[1:]
                current = None
    return found


def list_processes() -> list[ProcessFact]:
    """Point reading of the process table. cwd is filled for callers that need it."""
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,pgid=,lstart=,command="],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    rows: list[ProcessFact] = []
    for line in out.splitlines():
        text = line.strip()
        if not text:
            continue
        parts = text.split(None, 3)
        if len(parts) < 4:
            continue
        pid_s, ppid_s, pgid_s, rest = parts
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
            hydrated.append(
                ProcessFact(
                    row.pid, row.ppid, row.pgid, row.started_at, found.get(row.pid, ""), row.command, row.kind
                )
            )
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
    wait_s: float = 0.4,
) -> list[dict]:
    """Signal planned processes after a fresh identity check. Returns stop records."""
    if not planned:
        return []
    lookup = recheck or (lambda: live)
    current = {row.pid: row for row in lookup()}
    confirmed: list[ProcessFact] = []
    for row in planned:
        fresh = current.get(row.pid)
        if fresh is not None and identity_matches(fresh, row):
            confirmed.append(fresh)
    planned_ids = {row.pid for row in confirmed}
    by_group: dict[int, list[ProcessFact]] = {}
    for row in confirmed:
        by_group.setdefault(row.pgid, []).append(row)
    live_rows = list(current.values())
    signaled: set[int] = set()
    for pgid, members in by_group.items():
        if pgid <= 0:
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
        still = after.get(row.pid)
        if still is not None and identity_matches(still, row):
            try:
                signal_one(row.pid, signal.SIGKILL)
            except OSError:
                pass
        records.append(
            {
                "outcome": "stopped_default",
                "pid": row.pid,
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
) -> dict:
    table = list_processes() if live is None else list(live)
    if live is None:
        keys = _baseline_keys(baseline)
        interesting = {row.pid for row in owned}
        for row in table:
            if row.pid == os.getpid():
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
    )
    protected = {os.getpid()}
    to_stop = [row for row in to_stop if row.pid not in protected]
    kwargs = {}
    if signal_one is not None:
        kwargs["signal_one"] = signal_one
    if signal_group is not None:
        kwargs["signal_group"] = signal_group
    stopped = stop_planned(to_stop, table, recheck=recheck, **kwargs)
    return {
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
