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
    parser.add_argument("--json", action="store_true")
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
    health = session.get("health") or {}
    if args.json:
        import json
        print(json.dumps({"session": session, "health": health,
                          "project_cli": str(cli_path(root)), "session_id": identifier}, ensure_ascii=False))
        return 0
    print(session_summary(session))
    if health.get("reason"):
        print(health["reason"][:180])
    print(f"CLI {shlex.quote(str(cli_path(root)))} · session {identifier}")
    scope = f"--session-id {shlex.quote(identifier)}"
    project = shlex.quote(str(root))
    project_id = shlex.quote(str(session.get("project_id") or root.name))
    print(f"full-pass {scope} · note-workload {scope} --file - · session-status {scope} · formats <topic> · "
          f"record --project-root {project} --project-id {project_id} --events FILE|- (event JSON: formats memory) · "
          f"items --project-root {project}")
    print("SessionEnd stops workloads this session started unless kept. Every flag you need is above: "
          "skip --help, doctor and status; Trace internals are not for exploration.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
