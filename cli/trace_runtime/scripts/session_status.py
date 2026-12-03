#!/usr/bin/env python3
"""Show one session's health and usage."""
import argparse
import json
import sys
from pathlib import Path

from _runtime_path import ensure_trace_runtime

ensure_trace_runtime()

from trace_runtime.core import SchemaError
from trace_runtime.session_lifecycle import resolve
from trace_runtime.session import read_session, session_file
from trace_runtime.usage_tracking import latest_session_id, session_summary, unattributed_cli_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", "--session")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        root, identifier, _, _, _ = resolve(args.project_root, args.session_id)
        if args.session_id is None:
            latest = latest_session_id(root)
            active = (identifier if read_session_exists(root, identifier) and
                      not read_session(root, identifier).get("ended_at") else None)
            identifier = active or latest
        if identifier is None:
            print("No Trace sessions exist for this project.", file=sys.stderr)
            return 1
        document = read_session(root, identifier)
    except (SchemaError, OSError, ValueError) as exc:
        print(f"session-status failed: {exc}", file=sys.stderr)
        return 1
    count = unattributed_cli_count(root)
    if args.json:
        print(json.dumps({**document, "unattributed_cli_calls": count}, ensure_ascii=False))
    else:
        print(session_summary(document, unattributed_count=count))
    return 0


def read_session_exists(root: Path, identifier: str) -> bool:
    return session_file(root, identifier).is_file()


if __name__ == "__main__":
    raise SystemExit(main())
