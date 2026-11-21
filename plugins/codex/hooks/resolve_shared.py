"""Locate and load the Trace `shared` package for hook entrypoints.

Hooks ship beside plugins and must resolve whichever host copy is newest.
Keep this module free of Trace policy — only import path scoring.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path


def package_roots(here: Path) -> list[Path]:
    home = Path.home()
    roots: list[Path] = [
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
    src = home / ".trace" / "skills_source.txt"
    if src.is_file():
        try:
            recorded = Path(src.read_text(encoding="utf-8").strip()).expanduser()
            if recorded.is_dir():
                roots.append(recorded / "shared")
                roots.append(recorded.parent / "skills" / "shared")
        except OSError:
            pass
    return roots


def version_score(root: Path) -> int:
    score = 0
    if (root / "coverage_ledger.py").is_file():
        score += 100_000
    if (root / "approvals.py").is_file():
        score += 10_000
    if (root / "wake.py").is_file():
        score += 1_000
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


def load_shared(here: Path | None = None) -> Path | None:
    """Prefer the newest shared/trace-shared copy; register as `shared` on sys.modules."""
    base = here or Path(__file__).resolve()
    ranked = sorted(
        (
            (version_score(root), str(root), root)
            for root in package_roots(base)
            if (root / "project_root.py").is_file() or (root / "hook_queue.py").is_file()
        ),
        reverse=True,
    )
    if not ranked:
        return None
    root = ranked[0][2]
    pkg = types.ModuleType("shared")
    pkg.__path__ = [str(root)]
    sys.modules["shared"] = pkg
    return root
