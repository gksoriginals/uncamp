#!/usr/bin/env python3
"""Queue an agent-observed setup edit for the next Trace skill review.

This helper stores only the relative path and session metadata. It does not
read the file, scan the project, classify setup, or perform an action.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.hook_queue import enqueue_setup_review  # noqa: E402
from shared.project_root import trace_project_root  # noqa: E402
from shared.project_scope import skills_may_act  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--path", required=True, help="changed project-relative setup path")
    parser.add_argument("--host", default="unknown")
    parser.add_argument("--session-id", default="")
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    try:
        relative = Path(args.path)
        if relative.is_absolute() or not relative.parts or relative.as_posix() == "." or ".." in relative.parts or ".trace" in relative.parts:
            raise ValueError("path must be project-relative and outside .trace/")
        target = root / relative
        resolved_root = root.resolve()
        resolved_target = target.resolve(strict=False)
        if resolved_target != resolved_root and resolved_root not in resolved_target.parents:
            raise ValueError("path resolves outside the project")
        record = enqueue_setup_review(
            root, changed_path=relative.as_posix(), host=args.host,
            session_id=args.session_id,
        )
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps({"ok": record is not None, "queued": record is not None,
                      "changed_path": (record or {}).get("meta", {}).get("changed_path")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
