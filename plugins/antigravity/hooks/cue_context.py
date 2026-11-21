#!/usr/bin/env python3
"""SessionStart: inject Trace wake context when cues or signal diffs are pending.

Claude SessionStart hooks may return additionalContext. Fail-open and fast.
"""

from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path


def _package_roots(here: Path) -> list[Path]:
    home = Path.home()
    return [
        here.parents[1] / "shared",
        here.parents[2] / "shared",
        here.parents[1] / "trace-shared",
        here.parents[2] / "trace-shared",
        here.parents[1] / "skills" / "trace-shared",
        home / ".cursor" / "skills" / "trace-shared",
        home / ".agents" / "skills" / "trace-shared",
        home / ".claude" / "skills" / "trace-shared",
        home / ".gemini" / "antigravity" / "skills" / "trace-shared",
    ]


def _score(root: Path) -> int:
    score = 0
    if (root / "coverage_ledger.py").is_file():
        score += 100_000
    ver = root / "VERSION"
    if ver.is_file():
        try:
            parts = [int(p) for p in ver.read_text(encoding="utf-8").strip().split(".")[:3]]
            while len(parts) < 3:
                parts.append(0)
            score += parts[0] * 1_000_000 + parts[1] * 1_000 + parts[2]
        except ValueError:
            pass
    return score


def _load_shared(here: Path) -> Path | None:
    ranked = sorted(
        (
            (_score(root), root)
            for root in _package_roots(here)
            if (root / "project_root.py").is_file() or (root / "hook_queue.py").is_file()
        ),
        reverse=True,
    )
    if not ranked:
        return None
    root = ranked[0][1]
    pkg = types.ModuleType("shared")
    pkg.__path__ = [str(root)]
    sys.modules["shared"] = pkg
    return root


def main() -> int:
    here = Path(__file__).resolve()
    cwd = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    if _load_shared(here) is None:
        print("{}")
        return 0
    try:
        from shared.coverage_ledger import coverage_summary  # noqa: E402
        from shared.find_signals import collect_find_signals, diff_find_signals, load_find_signals  # noqa: E402
        from shared.hook_queue import list_pending_for_project  # noqa: E402
        from shared.preferences import read_mode  # noqa: E402
        from shared.project_root import trace_project_root  # noqa: E402
        from shared.project_scope import skills_may_act  # noqa: E402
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

    mode = read_mode(project)
    try:
        pending_queue = list_pending_for_project(project)
    except Exception:
        pending_queue = []
    try:
        coverage = coverage_summary(project)
    except Exception:
        coverage = {"pending_cues": 0}
    signals_changed = False
    try:
        previous = load_find_signals(project / ".trace" / "find-signals.json")
        current = collect_find_signals(project)
        signals_changed = bool(diff_find_signals(current, previous).get("changed"))
    except Exception:
        signals_changed = False

    if not pending_queue and not coverage.get("pending_cues") and not signals_changed:
        print("{}")
        return 0

    lines = [
        "Trace wake-up: pending cleanup cues or changed project-work signals.",
        f"Mode: {mode}. Always find, decide, and record Item / Actions.",
        "Run full_pass.py for this project, then walk Item / Actions.",
        "Remove only after harness ask or exact path+fingerprint approval.",
        "record_only forbids Trash; default allows consented enact.",
    ]
    if pending_queue:
        lines.append(f"Pending hook cues: {len(pending_queue)}.")
    if coverage.get("pending_cues"):
        lines.append(f"Coverage ledger pending sessions: {coverage['pending_cues']}.")
    if signals_changed:
        lines.append("find_signals reports changes since the last snapshot.")

    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": "\n".join(lines),
                }
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
