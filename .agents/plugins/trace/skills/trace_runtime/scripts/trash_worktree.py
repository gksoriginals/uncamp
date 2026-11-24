#!/usr/bin/env python3
"""Assess or Trash a linked git worktree, then prune (ADR-0009 / ADR-0052)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.trash import (  # noqa: E402
    WorktreeTrashError,
    assess_linked_worktree,
    trash_linked_worktree,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True, help="Absolute linked worktree path")
    parser.add_argument("--project-root", type=Path, default=None)
    parser.add_argument("--assess-only", action="store_true")
    parser.add_argument("--consent", action="store_true")
    parser.add_argument("--expected-fingerprint", default=None)
    parser.add_argument(
        "--force-blockers",
        action="store_true",
        help="Enact even when dirty/in-use/unique-ignored (still requires consent + fingerprint)",
    )
    parser.add_argument("--eval-trash", action="store_true")
    args = parser.parse_args(argv)
    if args.assess_only:
        print(json.dumps(assess_linked_worktree(args.path, project_root=args.project_root), indent=2))
        return 0
    if not args.expected_fingerprint:
        print(json.dumps({"ok": False, "error": "expected-fingerprint required for enact"}))
        return 2
    try:
        result = trash_linked_worktree(
            args.path,
            project_root=args.project_root,
            expected_fingerprint=args.expected_fingerprint,
            consent=args.consent,
            force_blockers=args.force_blockers,
            mode="eval" if args.eval_trash else "macos",
        )
    except WorktreeTrashError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
