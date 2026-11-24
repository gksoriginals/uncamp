#!/usr/bin/env python3
"""Record a session-owned workload from a JSON file or stdin, or start a kept one.

`tracectl keep -- CMD...` starts CMD detached from the agent's shell (a new session,
output in .trace/tmp) and records it as kept for this session in one step.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.hook_lifecycle import LATE_WARNING, _open_session, resolve
from trace_runtime.project_root import trace_project_root
from trace_runtime.workloads import list_processes
from trace_runtime.core import SchemaError, atomic_write_text, exclusive_lock  # noqa: E402
from trace_runtime.session import read_session, session_file, workloads_file  # noqa: E402


def _load(spec: str):
    if spec == "-":
        raw = sys.stdin.read()
    else:
        path = Path(spec)
        if not path.is_file():
            raise SchemaError("workload JSON must be a file path or - for stdin")
        raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    rows = data.get("workloads") if isinstance(data, dict) else data
    if isinstance(data, dict) and "pid" in data:
        rows = [data]
    if not isinstance(rows, list):
        raise SchemaError("workload JSON must be an object or a list")
    cleaned = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("pid"):
            raise SchemaError("each workload needs a live pid (pgid and ps started_at are optional)")
        if "keep" in row and type(row["keep"]) is not bool:
            raise SchemaError("workload keep must be a boolean")
        if "reason" in row and not isinstance(row["reason"], str):
            raise SchemaError("workload reason must be text")
        cleaned.append({
            "pid": int(row["pid"]),
            "ppid": int(row.get("ppid") or 0),
            "pgid": int(row.get("pgid") or 0),
            "started_at": " ".join(str(row.get("started_at") or "").split()),
            "cwd": str(row.get("cwd") or ""),
            "command": str(row.get("command") or ""),
            "kind": str(row.get("kind") or "process"),
            **({"keep": True} if row.get("keep") is True else {}),
            **({"reason": row["reason"].strip()} if row.get("keep") is True and row.get("reason", "").strip() else {}),
        })
    return cleaned


def _launch(project_root: Path, command: list[str], kind: str, reason: str) -> dict:
    """Start CMD in its own session so the agent shell's cleanup cannot end it."""
    root = trace_project_root(project_root)
    log = root / ".trace" / "tmp" / f"keep-{time.time_ns()}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "ab") as handle:
        proc = subprocess.Popen(command, cwd=Path.cwd(), stdin=subprocess.DEVNULL, stdout=handle,
                                stderr=subprocess.STDOUT, start_new_session=True)
    time.sleep(0.2)
    if proc.poll() is not None:
        raise SchemaError(f"kept command exited with {proc.returncode}; see {log}")
    current = next((row for row in list_processes() if row.pid == proc.pid), None)
    return {"pid": proc.pid, "ppid": 0, "pgid": current.pgid if current else 0,
            "started_at": current.started_at if current else "", "cwd": str(Path.cwd()),
            "command": " ".join(command), "kind": kind.strip() or "process", "keep": True,
            "log": str(log), **({"reason": reason.strip()} if reason.strip() else {})}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    parser.add_argument("--file", help="JSON file, or - for stdin")
    parser.add_argument("--json", action="store_true", help="Print the complete note receipt")
    parser.add_argument("--launch", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--kind", default="process", help="keep: workload kind (default process)")
    parser.add_argument("--reason", default="", help="keep: why the user wants it kept")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="keep: -- CMD [ARGS...]")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        if args.launch:
            if not command:
                raise SchemaError("usage: tracectl keep [--session-id ID] [--kind KIND] -- CMD [ARGS...]")
            notes = [_launch(args.project_root, command, args.kind, args.reason)]
        elif args.file and not command:
            notes = _load(args.file)
        else:
            raise SchemaError("note-workload needs --file FILE|- (use `tracectl keep -- CMD` to start a kept workload)")
        root, identifier, _, anchor, rows = resolve(args.project_root, args.session_id)
        live = {row.pid: row for row in rows}
        for note in notes:
            current = live.get(note["pid"])
            if not rows:
                # The agent's shell cannot read the process table; SessionEnd verifies the pid.
                note["unverified"] = True
                continue
            if current and not note["started_at"]:
                note.update(started_at=current.started_at, pgid=note["pgid"] or current.pgid)
            if not current or (current.started_at, current.pgid) != (note["started_at"], note["pgid"]):
                raise SchemaError(f"workload {note['pid']} does not match a live pid, start time and pgid")
            note["birth"] = current.birth
            note["ppid"] = current.ppid
            note["command"] = note["command"] or current.command
        path = workloads_file(root, identifier)
        with exclusive_lock(session_file(root, identifier)):
            previously_open = (session_file(root, identifier).is_file()
                               and not read_session(root, identifier).get("ended_at"))
            if previously_open and not rows:
                document = read_session(root, identifier)
            else:
                document = _open_session(root, session_id=identifier, project_id=root.name,
                                         late_open=True, host_anchor=anchor, require_host_link=True,
                                         process_rows=rows, reopen=True)
            if document.get("late_open") and not previously_open:
                print(LATE_WARNING, file=sys.stderr)
            existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
            def key(row):
                return row["pid"], row["started_at"], row["pgid"]
            combined = {key(row): row for row in [*existing, *notes]}
            atomic_write_text(path, json.dumps(list(combined.values()), indent=2) + "\n")
    except (SchemaError, OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"note-workload failed: {exc}", file=sys.stderr)
        return 1
    if args.launch:
        kept = notes[0]
        if args.json:
            print(json.dumps({"ok": True, "session_id": identifier, "pid": kept["pid"], "log": kept["log"]}))
        else:
            print(f"Kept pid {kept['pid']} for session {identifier} (log: {kept['log']})")
        return 0
    if args.json:
        print(json.dumps({"ok": True, "session_id": identifier, "late_open": document.get("late_open", False),
                          "count": len(combined), "path": str(path), "workloads": list(combined.values())}))
    else:
        print(f"Session {identifier} · {len(combined)} workloads noted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
