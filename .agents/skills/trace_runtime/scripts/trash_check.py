#!/usr/bin/env python3
"""Shared Trash policy check for skills and the Trace app (ADR-0051).

Does not move anything. Prints JSON:
  {"ok": true, "fingerprint": "...", "project_root": "..."}
  {"ok": false, "reason": "...", "fingerprint": "...", "project_root": "..."}
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.preferences import allows_cleanup, is_suppressed  # noqa: E402
from trace_runtime.project_root import trace_project_root  # noqa: E402
from trace_runtime.trash import (  # noqa: E402
    fingerprint,
    git_path_is_tracked_or_dirty,
    is_linked_worktree_path,
    is_never_delete,
    is_trace_state,
    is_trace_tmp,
    path_inside_project,
)


def evaluate(
    *,
    path: Path,
    project_root: Path,
    expected_fingerprint: str | None,
    never_touch: list[str],
) -> dict:
    root = trace_project_root(project_root)
    target = path.expanduser()
    fp = fingerprint(target) if target.exists() else "missing"
    payload = {"project_root": str(root), "fingerprint": fp, "path": str(target)}
    if not path_inside_project(target, root):
        return {**payload, "ok": False, "reason": "outside-selected-project"}
    if is_never_delete(target, never_touch=never_touch, trace_tmp_project_root=root):
        return {**payload, "ok": False, "reason": "never-delete"}
    if not allows_cleanup(root):
        return {**payload, "ok": False, "reason": "record-only"}
    if is_trace_state(target) and not is_trace_tmp(target, root):
        return {**payload, "ok": False, "reason": "trace-state"}
    if not target.exists():
        return {**payload, "ok": False, "reason": "missing"}
    if is_suppressed(root, location=str(target.resolve())):
        return {**payload, "ok": False, "reason": "suppressed"}
    if is_linked_worktree_path(target, root):
        return {**payload, "ok": False, "reason": "linked-worktree-agent-enact"}
    if git_path_is_tracked_or_dirty(target, root):
        return {**payload, "ok": False, "reason": "tracked-or-dirty-source"}
    if expected_fingerprint is not None and fp != expected_fingerprint:
        return {**payload, "ok": False, "reason": "fingerprint-mismatch"}
    return {**payload, "ok": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True, help="Absolute path to evaluate")
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--expected-fingerprint", default=None)
    parser.add_argument(
        "--never-touch",
        default="[]",
        help="JSON array of never-touch paths",
    )
    args = parser.parse_args(argv)
    try:
        never_touch = json.loads(args.never_touch)
        if not isinstance(never_touch, list):
            raise ValueError("never-touch must be a JSON array")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "reason": f"bad-never-touch:{exc}"}))
        return 2
    result = evaluate(
        path=args.path,
        project_root=args.project_root,
        expected_fingerprint=args.expected_fingerprint,
        never_touch=[str(x) for x in never_touch],
    )
    print(json.dumps(result))
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
