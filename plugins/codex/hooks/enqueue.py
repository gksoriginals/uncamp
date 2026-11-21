#!/usr/bin/env python3
"""Stop / session-end hook. Append one queue line and exit.

Does not scan the tree, read credential files, or delete anything.
Session-end / full_pass drains via shared.hook_queue (rewrites other projects).
"""

from __future__ import annotations

import argparse
import json
import os
import select
import sys
import stat
import types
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


def _package_roots(here: Path) -> list[Path]:
    """Candidate roots for the portable `shared` / `trace-shared` package.

    Works from repo `skills/hooks`, project `.trace/hooks`, and host plugin hooks —
    never assumes a particular clone path.
    """
    home = Path.home()
    roots: list[Path] = [
        here.parents[1] / "shared",  # skills/hooks → skills/shared
        here.parents[2] / "shared",
        here.parents[1] / "trace-shared",
        here.parents[2] / "trace-shared",
        here.parents[1] / "skills" / "trace-shared",
        home / ".cursor" / "skills" / "trace-shared",
        home / ".agents" / "skills" / "trace-shared",
        home / ".claude" / "skills" / "trace-shared",
        home / ".gemini" / "antigravity" / "skills" / "trace-shared",
    ]
    src = home / ".trace" / "skills_source.txt"
    if src.is_file():
        try:
            recorded = Path(src.read_text(encoding="utf-8").strip()).expanduser()
            if recorded.is_dir():
                roots.append(recorded / "shared")
                roots.append(recorded.parent / "skills" / "shared")
        except OSError:
            pass
    return roots


def _load_shared(here: Path) -> Path | None:
    for package_root in _package_roots(here):
        if (package_root / "project_root.py").is_file() or (package_root / "hook_queue.py").is_file():
            pkg = types.ModuleType("shared")
            pkg.__path__ = [str(package_root)]
            sys.modules["shared"] = pkg
            return package_root
    return None


def _resolve_project(cwd: Path, here: Path) -> Path:
    """Primary Trace project for this cwd (linked worktrees → primary)."""
    if _load_shared(here) is not None:
        from shared.project_root import trace_project_root  # noqa: E402

        return trace_project_root(cwd)
    return cwd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enqueue a Trace hook event")
    parser.add_argument("--event", default="stop")
    parser.add_argument("--host", default=os.environ.get("TRACE_HOST", "unknown"))
    parser.add_argument(
        "--drain",
        action="store_true",
        help="Drain this project's cues via shared.hook_queue (rewrites other projects)",
    )
    args = parser.parse_args(argv)

    home = Path(os.environ.get("TRACE_HOME", str(Path.home() / ".trace"))).expanduser()
    cwd = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    here = Path(__file__).resolve()
    project = _resolve_project(cwd, here)

    if args.drain:
        # Always go through the shared drain so other projects' rows are preserved.
        if _load_shared(here) is not None:
            from shared.hook_queue import drain_hooks  # noqa: E402

            rows = drain_hooks(project, home=home)
            print(json.dumps(rows))
            return 0
        print("[]")
        return 0

    if (project / ".trace" / "opt-out").is_file():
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
    for queue in (home / "hook-queue.jsonl", project / ".trace" / "hook-queue.jsonl"):
        try:
            _append(queue, line)
        except OSError:
            # A failed hint must not block normal harness completion.
            continue
    # Cue-to-run ledger (ADR-0057): pending until full_pass / session-end marks a follow.
    if _load_shared(here) is not None:
        try:
            from shared.coverage_ledger import record_cue  # noqa: E402

            record_cue(
                project,
                session_id=str(meta.get("session_id") or meta.get("conversation_id") or ""),
                host=args.host,
                event=args.event,
                enqueued_at=record["enqueued_at"],
                meta=meta,
            )
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
