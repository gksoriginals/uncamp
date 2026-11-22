#!/usr/bin/env python3
"""Record a session-owned workload from a JSON file or stdin. Does not accept inline text."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.schemas import SchemaError  # noqa: E402
from shared.session_contract import workloads_file  # noqa: E402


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
        if not isinstance(row, dict) or "pid" not in row:
            raise SchemaError("each workload needs pid, started_at, cwd, and command")
        cleaned.append({
            "pid": int(row["pid"]),
            "ppid": int(row.get("ppid") or 0),
            "pgid": int(row.get("pgid") or 0),
            "started_at": str(row.get("started_at") or ""),
            "cwd": str(row.get("cwd") or ""),
            "command": str(row.get("command") or ""),
            "kind": str(row.get("kind") or "process"),
        })
    return cleaned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--file", required=True, help="JSON file, or - for stdin")
    args = parser.parse_args(argv)
    try:
        rows = _load(args.file)
    except (SchemaError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"note-workload failed: {exc}", file=sys.stderr)
        return 1
    path = workloads_file(args.project_root, args.session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: list = []
    if path.is_file():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(previous, list):
                existing = previous
        except json.JSONDecodeError:
            existing = []
    known = {row.get("pid") for row in existing if isinstance(row, dict)}
    for row in rows:
        if row["pid"] not in known:
            existing.append(row)
    path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "count": len(existing), "path": str(path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
