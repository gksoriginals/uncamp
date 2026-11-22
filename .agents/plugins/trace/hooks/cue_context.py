#!/usr/bin/env python3
"""SessionStart adapter: inject Trace wake context for queued or unreconciled work.

Policy lives in shared.wake. This file only loads shared and formats host JSON
(Claude + Cursor shapes). Fail-open and fast.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

try:
    from resolve_shared import load_shared
except ImportError:
    load_shared = None  # type: ignore[assignment]


def main() -> int:
    here = Path(__file__).resolve()
    cwd = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    host = os.environ.get("TRACE_HOST", "")
    if load_shared is None or load_shared(here) is None:
        print("{}")
        return 0
    try:
        from shared.project_root import trace_project_root  # noqa: E402
        from shared.project_scope import skills_may_act  # noqa: E402
        from shared.wake import assess_project_wake, format_wake_hook_output  # noqa: E402
    except Exception:
        print("{}")
        return 0

    try:
        project = trace_project_root(cwd)
    except Exception:
        print("{}")
        return 0
    if not skills_may_act(project):
        print("{}")
        return 0

    try:
        assessment = assess_project_wake(project)
        try:
            from shared.hook_queue import handoff_stranded  # noqa: E402

            handed = handoff_stranded(project)
        except Exception:
            handed = []
        if handed and not assessment.get("wake"):
            assessment = dict(assessment)
            assessment["wake"] = True
            assessment["message"] = (
                f"{len(handed)} queued cues are in .trace/pending-cues.jsonl. "
                "Run `tracectl brief` for the short entry points."
            )
        payload = format_wake_hook_output(assessment, host=host)
    except Exception:
        print("{}")
        return 0
    print(json.dumps(payload, ensure_ascii=False) if payload else "{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
