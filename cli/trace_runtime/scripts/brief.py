#!/usr/bin/env python3
"""Show the current session and the Trace commands a coding agent needs."""
from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path

from _runtime_path import ensure_trace_runtime

ensure_trace_runtime()

from trace_runtime.hook_lifecycle import cli_path, ensure_window, resolve, session_summary
from trace_runtime.project_root import skills_may_act

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    args = parser.parse_args(argv)
    if not skills_may_act(args.project_root):
        print("Project is not Trace-configured or is opted out.")
        return 0
    try:
        root, identifier, _, anchor, rows = resolve(args.project_root, args.session_id)
        session = ensure_window(root, identifier, anchor, rows)
    except (OSError, ValueError) as exc:
        print(f"brief failed: {exc}", file=sys.stderr)
        return 1
    print(session_summary(session))
    health = session.get("health") or {}
    if health.get("reason"):
        print(health["reason"])
    print(f"Project CLI {shlex.quote(str(cli_path(root)))}")
    print("CLI JSON contracts: docs/cli-contract.md")
    scope = f"--session-id {shlex.quote(identifier)}"
    print(f"  full-pass {scope}\n  note-workload {scope} --file -\n  session-status {scope}")
    print("  formats <topic>")
    print("Use .trace/tmp for inputs and logs. Walk Item / Actions. Trash needs consent.")
    print("Never read .trace/sessions or .trace/state files; use session-status or brief.")
    print("Stop checkpoints usage. SessionEnd stops owned workloads unless kept.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
