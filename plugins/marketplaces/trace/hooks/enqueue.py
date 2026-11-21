#!/usr/bin/env python3
"""Stop / session-end hook. Append one queue line and exit.

Does not scan the tree, read credential files, or delete anything.
The app or the next session drains ~/.trace/hook-queue.jsonl.
"""

from __future__ import annotations

import argparse
import json
import os
import select
import sys
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

SAFE_KEYS = ("hook_event_name", "conversation_id", "session_id", "cwd", "event")


def _read_stdin() -> dict:
    if sys.stdin.isatty():
        return {}
    # Never wait for EOF: a harness can leave the write side open after its payload.
    # Read only currently available bytes, with a fixed payload-size ceiling.
    try:
        fd = sys.stdin.fileno()
        ready, _, _ = select.select([fd], [], [], 0.05)
        if not ready:
            return {}
        raw = os.read(fd, 8192)
        payload = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (OSError, ValueError, UnicodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {key: str(payload[key])[:512] for key in SAFE_KEYS if payload.get(key) not in (None, "")}


def _append(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Append once, without an fsync on the harness stop path. This queue is a
    # catch-up hint, not the durable cleanup journal or a coverage receipt.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NONBLOCK, 0o600)
    try:
        if stat.S_ISREG(os.fstat(fd).st_mode):
            os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enqueue a Trace hook event")
    parser.add_argument("--event", default="stop")
    parser.add_argument("--host", default=os.environ.get("TRACE_HOST", "unknown"))
    parser.add_argument("--drain", action="store_true")
    args = parser.parse_args(argv)

    home = Path(os.environ.get("TRACE_HOME", str(Path.home() / ".trace"))).expanduser()
    project = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    if (project / ".trace" / "opt-out").is_file():
        return 0
    shared = home / "hook-queue.jsonl"

    if args.drain:
        if not shared.is_file():
            print("[]")
            return 0
        rotated = shared.with_name(shared.name + ".drain-" + uuid.uuid4().hex)
        try:
            shared.rename(rotated)
        except FileNotFoundError:
            print("[]")
            return 0
        lines = rotated.read_text(encoding="utf-8").splitlines()
        rotated.unlink()
        print(json.dumps(lines))
        return 0

    # Stop hooks must not create Trace state in an unrelated working folder.
    if not (project / ".trace").is_dir():
        return 0

    meta = _read_stdin()
    record = {
        "schema_version": 1,
        "kind": "hook",
        "event": args.event,
        "host": args.host,
        "project": str(project),
        "enqueued_at": datetime.now(timezone.utc).isoformat(),
        "meta": meta,
        "note": "drain in the app or the next session; do not clean up in the hook",
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    for queue in (shared, project / ".trace" / "hook-queue.jsonl"):
        try:
            _append(queue, line)
        except OSError:
            # A failed hint must not block normal harness completion. Another
            # writable queue can still preserve it; no scan or retry is started.
            continue
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
