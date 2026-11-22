#!/usr/bin/env python3
"""Show the current session and the Trace commands a coding agent needs."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _shared_path import ensure_shared

ensure_shared()

from shared.hook_lifecycle import ensure_window, resolve
from shared.project_root import skills_may_act

BRIEF = """\
Trace tracks storage, workloads, setup and health. Aim for an idle baseline.
Use the host session ID or the ID printed here. Never invent one.
Run tracectl formats for exact JSON and examples. Use .trace/tmp for inputs and logs.
Start long-lived workloads detached with their own process group and redirected stdio. Record their identity with note-workload.
Session-end stops session-owned workloads by default unless the user asked to keep them. Trash needs approval.
Use full-pass to walk Item / Actions and drain-hooks for cue inspection. Pass known usage to session-end --tokens.
Late or short windows report partial health.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    args = parser.parse_args(argv)
    print(BRIEF.strip())
    if not skills_may_act(args.project_root):
        return 0
    try:
        root, identifier, _, anchor, rows = resolve(args.project_root, args.session_id)
        session = ensure_window(root, identifier, anchor, rows)
    except (OSError, ValueError) as exc:
        print(f"brief failed: {exc}", file=sys.stderr)
        return 1
    health = session.get("health") or {}
    if session.get("late_open") and not health:
        print(f"Session {identifier}. Partial health baseline (late_open: true).")
    else:
        print(f"Session {identifier}. {health.get('reason') or health.get('label') or 'Baseline captured.'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
