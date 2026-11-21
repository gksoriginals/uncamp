#!/usr/bin/env python3
"""Exact-item standing consent check (kind lock ≠ Trash permission)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.approvals import load_project_approvals  # noqa: E402
from shared.consent import require_exact_or_ask  # noqa: E402
from shared.project_root import trace_project_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--path", required=True, help="Absolute path to the candidate")
    parser.add_argument("--expected-fingerprint", default=None)
    parser.add_argument(
        "--approvals-json",
        default=None,
        help='JSON list of {"path","fingerprint"} standing approvals',
    )
    parser.add_argument(
        "--from-memory",
        action="store_true",
        help="Load standing approvals from current item_instruction.approvals",
    )
    parser.add_argument("--this-turn-consent", action="store_true")
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    approvals: list = []
    if args.approvals_json:
        try:
            loaded = json.loads(args.approvals_json)
        except json.JSONDecodeError as exc:
            print(json.dumps({"ok": False, "error": f"approvals-json: {exc}"}))
            return 2
        if isinstance(loaded, list):
            approvals.extend(loaded)
    # Default: also read memory when --from-memory or when no explicit approvals-json.
    if args.from_memory or args.approvals_json is None:
        approvals.extend(load_project_approvals(root))
    decision = require_exact_or_ask(
        args.path,
        expected_fingerprint=args.expected_fingerprint,
        approvals=approvals,
        this_turn_consent=args.this_turn_consent,
    )
    print(
        json.dumps(
            {
                "ok": True,
                "project_root": str(root),
                "approvals_considered": len(approvals),
                **decision,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
