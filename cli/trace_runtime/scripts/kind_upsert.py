#!/usr/bin/env python3
"""Register a harness-chosen project resource kind for Item / Actions."""
import argparse
import json
import re
from pathlib import Path

from _runtime_path import ensure_trace_runtime

ensure_trace_runtime()

from trace_runtime.resource_kinds import ALLOWED_SYMBOLS, categories_path, upsert_category
from trace_runtime.core import exclusive_lock
from trace_runtime.project_root import skills_may_act, trace_project_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--symbol", default="folder", choices=sorted(ALLOWED_SYMBOLS))
    args = parser.parse_args()
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        parser.error("Project is not Trace-configured or is opted out")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.id) or not args.title.strip():
        parser.error("Use a lower-case kind ID and a nonempty title")
    with exclusive_lock(categories_path(root)):
        row = upsert_category(root, kind_id=args.id, title=args.title.strip(), symbol=args.symbol)
    print(json.dumps(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
