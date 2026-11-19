#!/usr/bin/env python3
"""CLI: assess linked git worktrees (ADR-0009). JSON on stdout."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.worktrees import assess_all, assess_worktree  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assess linked git worktrees for Trace")
    parser.add_argument("--repo", required=True, help="Primary repository root")
    parser.add_argument("--path", help="Single worktree path (default: all linked)")
    parser.add_argument("--no-fetch", action="store_true", help="Skip git fetch")
    args = parser.parse_args(argv)
    repo = Path(args.repo).expanduser()
    fetch = not args.no_fetch
    if args.path:
        results = [assess_worktree(repo, args.path, fetch=fetch)]
    else:
        results = assess_all(repo, fetch=fetch)
    print(json.dumps([r.to_dict() for r in results], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
