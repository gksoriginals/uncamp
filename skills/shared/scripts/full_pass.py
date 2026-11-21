#!/usr/bin/env python3
"""Full-mode wake-up: drain hooks, peek reconcile hint, list locked Item / Actions.

Does not enact. The coding agent walks the returned items and enacts clear
approvals (Trash via trash_path.py with --expected-fingerprint, prune, etc.).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.coverage_ledger import coverage_summary, record_pass  # noqa: E402
from shared.hook_queue import drain_hooks  # noqa: E402
from shared.items import current_items  # noqa: E402
from shared.memory import read_events  # noqa: E402
from shared.preferences import read_mode  # noqa: E402
from shared.project_root import trace_project_root  # noqa: E402
from shared.project_scope import skills_may_act  # noqa: E402
from shared.reconcile_hint import peek_reconcile  # noqa: E402
from shared.trash_ledger import open_only_copy_risks  # noqa: E402


def _items(root: Path) -> list[dict]:
    source = root / ".trace" / "memory"
    if not source.exists():
        source = root / ".trace" / "memory.jsonl"
    if not source.exists():
        return []
    return current_items(read_events(source), project_root=root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--drain",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Drain hook queues for this project (default: true)",
    )
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "skills_may_act:false",
                    "project_root": str(root),
                    "hint": "Project is not Trace-configured or is opted out.",
                }
            )
        )
        return 2
    mode = read_mode(root)
    hooks = drain_hooks(root) if args.drain else []
    if hooks:
        record_pass(root, drained=hooks, source="full_pass", status="started")
    hint = peek_reconcile(root)
    items = _items(root)
    coverage = coverage_summary(root)
    trash_risks = open_only_copy_risks(root)
    payload = {
        "ok": True,
        "project_root": str(root),
        "mode": mode,
        "hooks_drained": hooks,
        "reconcile_hint": hint,
        "coverage": coverage,
        "trash_only_copy_risks": trash_risks,
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "path": row.get("path"),
                "action": row.get("action"),
            }
            for row in items
        ],
        "next": (
            "Discovery: lock Item / Actions only; never Trash. "
            "Full: walk every item; enact clear approvals with fingerprint recheck; "
            "ask in the coding harness on conflict; consume reconcile hint after the walk. "
            "Do not park ordinary doubts in Decide-later. "
            "Tool-native cleanup (Docker, caches, DerivedData): harness chooses how; "
            "record tool_removed and measure after. Surface only_copy_in_trash risks before the user empties Trash."
            if mode == "full"
            else "Discovery: investigate and lock only; never destructive enact."
        ),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
