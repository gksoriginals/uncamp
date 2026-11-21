#!/usr/bin/env python3
"""Copy unique files aside under .trace/rescue/ before Trash (not macOS restore)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.project_root import trace_project_root  # noqa: E402
from shared.project_scope import skills_may_act  # noqa: E402
from shared.rescue import rescue_paths  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--path", action="append", default=[], help="Absolute or project-relative path")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    if not args.path:
        print(json.dumps({"ok": False, "error": "at-least-one --path required"}))
        return 2
    result = rescue_paths(root, args.path, dry_run=args.dry_run)
    print(json.dumps({"ok": True, **result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
