"""Stop session-owned workloads by process tree and process group.

Identity is pid + start time + cwd/command, rechecked immediately before a
signal. Keep-items stay. Processes that are not in the owned set are never
signaled. Detached daemons (new session, reparented) are included when they
were started during the session, their cwd is the project, and their command
matches a tool the session started (nx, esbuild, vite, and the same tokens).
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DETACHED_TOOLS = ("nx", "esbuild", "vite")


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
    return str(started_at) >= str(session_started_at)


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
) -> tuple[list[ProcessFact], list[ProcessFact]]:
    """Return (to_stop, kept) from the live table. Non-owned pids are absent from both."""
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
    owned_commands = " ".join(row.command.lower() for row in matched)
    for row in live:
        if row.pid in owned_ids:
            continue
        if not _under(row.cwd, project_root):
            continue
        if session_started_at and not _started_on_or_after(row.started_at, session_started_at):
            continue
        command = row.command.lower()
        tool = next((name for name in DETACHED_TOOLS if name in command), "")
        if not tool:
            continue
        if tool in owned_commands or any(name in owned_commands for name in DETACHED_TOOLS):
            owned_ids.add(row.pid)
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
    return to_stop, kept


def _process_cwd(pid: int) -> str:
    proc = Path(f"/proc/{pid}/cwd")
    try:
        if proc.exists():
            return os.path.realpath(proc)
    except OSError:
        pass
    try:
        out = subprocess.check_output(
            ["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in out.splitlines():
        if line.startswith("n"):
            return line[1:]
    return ""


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
    hydrated: list[ProcessFact] = []
    for row in rows:
        if row.pid in pids and not row.cwd:
            hydrated.append(
                ProcessFact(
                    row.pid, row.ppid, row.pgid, row.started_at, _process_cwd(row.pid), row.command, row.kind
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
    live: list[ProcessFact] | None = None,
    recheck: Callable[[], list[ProcessFact]] | None = None,
    signal_one: SignalFn | None = None,
    signal_group: Callable[[int, int], None] | None = None,
) -> dict:
    table = list_processes() if live is None else list(live)
    if live is None:
        interesting = {row.pid for row in owned}
        interesting.update(row.pid for row in table if _under(row.cwd, project_root))
        table = hydrate_cwd(table, interesting)
    to_stop, kept = plan_stops(
        owned,
        table,
        project_root=project_root,
        session_started_at=session_started_at,
        keep_pids=keep_pids,
        keep_kinds=keep_kinds,
    )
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
    }
