"""Trace session records: which workloads the agent noted, and when the session ended.

Trace does not score sessions, take baselines or decide what to stop. A session
record holds the agent's workload notes and, at finish, which of them are still
running, so the agent can follow its own end-of-task decisions.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import SchemaError, atomic_write_text, exclusive_lock

SCHEMA_VERSION = 1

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










def read_session(project_root: Path | str, session_id: str) -> dict[str, Any]:
    path = session_file(project_root, session_id)
    if not path.is_file():
        raise SchemaError(f"no session file at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise SchemaError("session schema_version must be 1")
    return data


def write_session(project_root: Path | str, document: dict[str, Any]) -> Path:
    path = session_file(project_root, document["session_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    return path


def new_session(*, session_id: str, project_root: Path, agent: str = "unknown",
                host_anchor: dict | None = None) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "session_id": session_id, "project_id": project_root.name,
            "project_root": str(project_root), "agent": agent or "unknown", "started_at": utc_now(),
            "ended_at": None, "host_anchor": host_anchor}


# Host identity.
#
# Accept session, conversation, then thread IDs. An explicit host value wins
# against a CLI alias. A headless process uses its host environment or a
# local ID derived from its process-session identity. No project-wide active
# session is inferred, since multiple coding sessions can share a checkout.

ENV_FIELDS = ("CODEX_THREAD_ID", "CURSOR_SESSION_ID", "CLAUDE_SESSION_ID", "TRACE_SESSION_ID")


def _id(value) -> str:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value and len(value) <= 512 and not any(ord(char) < 32 for char in value):
            return value
    return ""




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
    if anchor:
        anchor_row = by_pid.get(anchor["pid"])
        parent = by_pid.get(anchor_row.ppid) if anchor_row else None
        anchor = {**anchor, "parent": _identity(parent) if parent and parent.pid > 1 else None}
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
        chosen = requested  # Recover notes written before host identity was recorded.
    else:
        chosen = key
    aliases = [value for value in (requested, key) if value and value != chosen]
    return chosen, aliases, anchor




# Session operations used by the MCP server.

def resolve(project_root: Path | str, requested: str | None):
    """Resolve the caller's session: (root, session_id, aliases, host_anchor, live process rows)."""
    from .project_root import skills_may_act, trace_project_root
    from .workloads import list_processes
    root = trace_project_root(project_root)
    if not skills_may_act(root):
        raise ValueError("Project is not Trace-configured or is opted out")
    rows = list_processes()
    identifier, aliases, anchor = cli_identity(root, requested, rows)
    return root, identifier, aliases, anchor, rows


def load_notes(project_root: Path, session_id: str) -> list[dict[str, Any]]:
    path = workloads_file(project_root, session_id)
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = rows.get("workloads") if isinstance(rows, dict) else rows
    return [row for row in rows or [] if isinstance(row, dict) and str(row.get("pid", "")).isdecimal()]


def _fact(note: dict[str, Any]):
    from .workloads import ProcessFact
    return ProcessFact(pid=int(note["pid"]), ppid=int(note.get("ppid") or 0), pgid=int(note.get("pgid") or 0),
                       started_at=str(note.get("started_at") or ""), cwd=str(note.get("cwd") or ""),
                       command=str(note.get("command") or ""), kind=str(note.get("kind") or "process"),
                       birth=note.get("birth"))


def listening_ports(pid: int) -> list[int]:
    """TCP ports this process or any of its descendants listens on (an npm wrapper's node child, for example)."""
    import subprocess
    table = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True, check=False).stdout
    children: dict[int, list[int]] = {}
    for line in table.splitlines():
        parts = line.split()
        if len(parts) == 2 and all(part.isdecimal() for part in parts):
            children.setdefault(int(parts[1]), []).append(int(parts[0]))
    family, queue = {int(pid)}, [int(pid)]
    while queue:
        for child in children.get(queue.pop(), []):
            if child not in family:
                family.add(child)
                queue.append(child)
    out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-F", "pn"], capture_output=True, text=True,
                         check=False).stdout
    ports: set[int] = set()
    current = None
    for line in out.splitlines():
        if line.startswith("p") and line[1:].isdecimal():
            current = int(line[1:])
        elif line.startswith("n") and current in family and ":" in line:
            tail = line.rsplit(":", 1)[1]
            if tail.isdecimal():
                ports.add(int(tail))
    return sorted(ports)


def note_workload(project_root: Path | str, pid: int, *, session_id: str | None = None,
                  kind: str = "process", reason: str = "", agent: str = "unknown",
                  port: int | None = None) -> tuple[str, list[dict]]:
    """Record a live PID's identity and purpose in the caller's session. Opens the session if needed."""
    from .workloads import executable_path
    root, identifier, _, anchor, processes = resolve(project_root, session_id)
    matches = [row for row in processes if row.pid == pid]
    if processes and not matches:
        raise SchemaError(f"workload {pid} is not a live process")
    current = matches[0] if matches else None
    note: dict[str, Any] = {"pid": pid, "kind": kind or "process", "noted_at": utc_now()}
    if current:
        note.update(ppid=current.ppid, pgid=current.pgid, started_at=current.started_at, cwd=current.cwd,
                    command=current.command, birth=current.birth,
                    executable=executable_path(pid, current.command))
    else:
        note["unverified"] = True
    if reason.strip():
        note["reason"] = reason.strip()
    ports = listening_ports(pid)
    if port and int(port) not in ports:
        ports.append(int(port))
    if ports:
        note["ports"] = sorted(ports)
    path = workloads_file(root, identifier)
    with exclusive_lock(session_file(root, identifier)):
        document = read_session(root, identifier) if session_file(root, identifier).is_file() else None
        if document is None or document.get("ended_at"):
            document = new_session(session_id=identifier, project_root=root, agent=agent, host_anchor=anchor)
            write_session(root, document)
        key = lambda row: (row.get("pid"), row.get("started_at"), row.get("pgid"))
        combined = {key(row): row for row in load_notes(root, identifier)}
        if key(note) in combined and "decision" in combined[key(note)]:
            note["decision"] = combined[key(note)]["decision"]  # re-noting keeps the recorded decision
        combined[key(note)] = note
        atomic_write_text(path, json.dumps(list(combined.values()), indent=2) + "\n")
    return identifier, list(combined.values())


def listening_pid(port: int) -> int:
    """PID listening on a local TCP port, for agents that know the port but not the PID."""
    import subprocess
    out = subprocess.run(["lsof", "-nP", f"-iTCP:{int(port)}", "-sTCP:LISTEN", "-t"],
                         capture_output=True, text=True, check=False).stdout
    pids = sorted({int(line) for line in out.split() if line.isdecimal()})
    if not pids:
        raise SchemaError(f"nothing is listening on port {port}")
    if len(pids) > 1:
        raise SchemaError(f"several processes listen on port {port} ({', '.join(map(str, pids))}); pass the pid you started")
    return pids[0]


def undecided(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Noted resources with no recorded end-of-task decision."""
    return [row for row in notes if not isinstance(row.get("decision"), dict)]


def record_decision(project_root: Path | str, pid: int, *, outcome: str, event_id: str,
                    session_id: str | None = None) -> tuple[str, list[dict]]:
    """Attach a recorded memory decision (stop or keep) to a resource noted in this session."""
    if outcome not in {"stop", "keep"}:
        raise SchemaError("decision must be 'stop' or 'keep'")
    root, identifier, aliases, _, _ = resolve(project_root, session_id)
    names = list(dict.fromkeys([identifier, *aliases]))
    with exclusive_lock(session_file(root, identifier)):
        changed = False
        for name in names:
            rows = load_notes(root, name)
            hit = False
            for row in rows:
                if int(row["pid"]) == int(pid):
                    row["decision"] = {"outcome": outcome, "event_id": event_id, "at": utc_now()}
                    hit = True
            if hit:
                atomic_write_text(workloads_file(root, name), json.dumps(rows, indent=2) + "\n")
                changed = True
        if not changed:
            raise SchemaError(f"resource {pid} was not noted in this session; note it with trace_note_workload first")
    notes = [row for name in names for row in load_notes(root, name)]
    return identifier, notes


def decision_message(rows: list[dict[str, Any]]) -> str:
    listed = ", ".join(f"{row['pid']}" + (f" ({row['reason']})" if row.get("reason") else "") for row in rows)
    return ("Not closed: no end-of-task decision is recorded for " + listed + ". For each one, call "
            "trace_record_resource_decision with decision 'stop' (then stop it) or 'keep'. A keep needs the user's "
            "own words, asking to leave it running after the task, as a source starting with 'user:' (if unsure, ask "
            "the user first), or memory_event_id of a memory entry the user confirmed. "
            "If an existing memory entry already covers it, pass that entry's memory_event_id. Then finish again.")


def _still_running(note: dict[str, Any], live) -> bool:
    from .workloads import identity_matches
    if note.get("unverified") or not note.get("started_at"):
        return any(row.pid == int(note["pid"]) and not row.state.startswith("Z") for row in live)
    expected = _fact(note)
    return any(row.pid == expected.pid and not row.state.startswith("Z") and identity_matches(row, expected)
               for row in live)


class DecisionMissing(SchemaError):
    def __init__(self, message: str, pids: list[int]):
        super().__init__(message)
        self.pids = pids


def finish_session(project_root: Path | str, session_id: str | None = None) -> tuple[str, dict | None]:
    """Close the caller's session record and list which noted workloads are still running.

    Trace reports facts only; whether a running workload should have stayed is the agent's decision.
    It refuses to close while a noted resource has no recorded decision (DecisionMissing); it never
    checks what the decision is beyond that.
    """
    root, identifier, aliases, _, live = resolve(project_root, session_id)
    if not session_file(root, identifier).is_file():
        return identifier, None
    with exclusive_lock(session_file(root, identifier)):
        document = read_session(root, identifier)
        if document.get("ended_at"):
            return identifier, document
        notes = [row for name in dict.fromkeys([identifier, *aliases]) for row in load_notes(root, name)]
        missing = undecided(notes)
        if missing:
            raise DecisionMissing(decision_message(missing), [int(row["pid"]) for row in missing])
        document["workloads"] = [{**{key: row.get(key) for key in ("pid", "kind", "reason", "started_at", "command", "decision")},
                                  "running": _still_running(row, live)} for row in notes]
        document["ended_at"] = utc_now()
        write_session(root, document)
    return identifier, document


def stop_noted_workload(project_root: Path | str, pid: int, *, session_id: str | None = None,
                        grace_seconds: float = 5.0) -> dict[str, Any]:
    """Stop a workload noted in this session after a fresh identity check: SIGTERM, wait, then SIGKILL."""
    from .workloads import descendants, list_processes, stop_planned
    root, identifier, aliases, _, live = resolve(project_root, session_id)
    notes = [row for name in dict.fromkeys([identifier, *aliases]) for row in load_notes(root, name)
             if int(row["pid"]) == pid]
    if not notes:
        raise SchemaError(f"workload {pid} was not noted in this session; note it with trace_note_workload first")
    note = notes[-1]
    if note.get("unverified") or not note.get("started_at"):
        raise SchemaError(f"workload {pid} has no verified identity; stop it with the project's native lifecycle")
    expected = _fact(note)
    if not _still_running(note, live):
        return {"pid": pid, "session_id": identifier, "stopped": False, "gone": True,
                "detail": "The noted process is no longer running (or its PID now belongs to another process)."}
    by_pid = {row.pid: row for row in live}
    tree = [by_pid[child] for child in sorted(descendants(live, {pid}) - {pid}) if child in by_pid]
    planned = [expected, *tree]
    records = stop_planned(planned, live, recheck=list_processes, wait_s=max(0.0, float(grace_seconds)))
    gone = not _still_running(note, list_processes())
    return {"pid": pid, "session_id": identifier, "stopped": any(row["pid"] == pid for row in records),
            "gone": gone, "also_stopped": [row["pid"] for row in records if row["pid"] != pid],
            "detail": "Stopped and verified gone." if gone else "The process is still running after SIGKILL; check it natively."}
