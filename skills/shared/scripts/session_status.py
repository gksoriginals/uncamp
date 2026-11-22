#!/usr/bin/env python3
"""Show one session's health and usage."""
import argparse
import json
import sys
from pathlib import Path

from _shared_path import ensure_shared

ensure_shared()

from shared.core import SchemaError
from shared.hook_lifecycle import resolve, session_summary
from shared.session import read_session


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", "--session")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        root, identifier, _, _, _ = resolve(args.project_root, args.session_id)
        document = read_session(root, identifier)
    except (SchemaError, OSError, ValueError) as exc:
        print(f"session-status failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(document, ensure_ascii=False) if args.json else session_summary(document))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
