#!/usr/bin/env python3
"""Emit cheap find-signal facts for a project (no decide / no Trash)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.find_signals import (  # noqa: E402
    collect_find_signals,
    evaluate_find_signals,
    write_find_signals,
)
from shared.project_root import trace_project_root  # noqa: E402
from shared.project_scope import skills_may_act  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true", help="Write .trace/find-signals.json")
    parser.add_argument(
        "--diff",
        action="store_true",
        help="Compare a fresh snapshot to .trace/find-signals.json (or --against)",
    )
    parser.add_argument("--against", type=Path, default=None, help="Previous snapshot JSON path")
    parser.add_argument(
        "--profile",
        choices=("full", "cheap"),
        default="full",
        help="full includes sizes/docker; cheap is worktrees+lockfiles (SessionStart)",
    )
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    if args.diff:
        result = evaluate_find_signals(
            root,
            write_baseline=True,
            refresh=bool(args.write),
            against=args.against,
            profile=args.profile,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "project_root": result["project_root"],
                    "diff": result["diff"],
                    "current": result["current"],
                    "path": result.get("path"),
                    "baseline_written": result.get("baseline_written"),
                    "refreshed": result.get("refreshed"),
                },
                ensure_ascii=False,
            )
        )
        return 0
    if args.write:
        path = write_find_signals(root, profile=args.profile)
        print(json.dumps({"ok": True, "path": str(path), "project_root": str(root), "profile": args.profile}))
        return 0
    print(json.dumps(collect_find_signals(root, profile=args.profile), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
