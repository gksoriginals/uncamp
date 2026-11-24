#!/usr/bin/env python3
"""Record a session-owned workload from a JSON file or stdin. Does not accept inline text."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.hook_lifecycle import LATE_WARNING, _open_session, resolve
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
        required = ("pid",) if isinstance(row, dict) and row.get("keep") is True else ("pid", "pgid", "started_at")
        if not isinstance(row, dict) or not all(row.get(key) for key in required):
            raise SchemaError("each workload needs a live pid, pgid and exact ps started_at (a keep request needs only its pid)")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    parser.add_argument("--file", required=True, help="JSON file, or - for stdin")
    parser.add_argument("--json", action="store_true", help="Print the complete note receipt")
    args = parser.parse_args(argv)
    try:
        notes = _load(args.file)
        root, identifier, _, anchor, rows = resolve(args.project_root, args.session_id)
        live = {row.pid: row for row in rows}
        for note in notes:
            current = live.get(note["pid"])
            if note.get("keep") and not rows:
                # The agent's shell cannot read the process table; SessionEnd verifies the pid.
                note["unverified"] = True
                continue
            if current and note.get("keep") and not note["started_at"]:
                note.update(started_at=current.started_at, pgid=current.pgid)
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
    if args.json:
        print(json.dumps({"ok": True, "session_id": identifier, "late_open": document.get("late_open", False),
                          "count": len(combined), "path": str(path), "workloads": list(combined.values())}))
    else:
        print(f"Session {identifier} · {len(combined)} workloads noted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
