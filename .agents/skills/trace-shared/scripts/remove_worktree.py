#!/usr/bin/env python3
"""CLI: Trash a linked worktree after ADR-0009 recheck (Full mode only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.worktrees import remove_worktree  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remove a linked worktree via Trash + prune")
    parser.add_argument("--repo", required=True, help="Primary repository root")
    parser.add_argument("--path", required=True, help="Linked worktree path")
    parser.add_argument("--consent", action="store_true", help="Explicit user consent for this path")
    parser.add_argument(
        "--macos-trash",
        action="store_true",
        help="Use macOS Trash (default: eval trash under repo)",
    )
    args = parser.parse_args(argv)
    result = remove_worktree(
        args.repo,
        args.path,
        consent=args.consent,
        mode="macos" if args.macos_trash else "eval",
    )
    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
