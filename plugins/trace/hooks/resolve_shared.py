"""Locate Trace's private CLI package for hook entrypoints.

Hooks can run from the source checkout, a project package, or a host skills
package. This module only resolves import roots; it contains no Trace policy.
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path


def package_roots(here: Path) -> list[Path]:
    home = Path.home()
    cwd = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    roots = [parent / ".trace" / "skills" / "trace_runtime"
             for parent in (cwd, *cwd.parents)]
    if here.parent.parent.name == ".trace":
        roots.insert(0, here.parent.parent / "skills" / "trace_runtime")
    roots.extend([
        home / ".trace" / "runtime" / "trace_runtime",
        here.parents[3] / "cli" / "trace_runtime",
        home / ".cursor" / "skills" / "trace_runtime",
        home / ".agents" / "skills" / "trace_runtime",
        home / ".claude" / "skills" / "trace_runtime",
        home / ".gemini" / "antigravity" / "skills" / "trace_runtime",
    ])
    source = home / ".trace" / "skills_source.txt"
    if source.is_file():
        try:
            roots.append(Path(source.read_text(encoding="utf-8").strip()).expanduser()
                         / "cli" / "trace_runtime")
        except OSError:
            pass
    return roots


def version_score(root: Path) -> int:
    score = 0
    for filename, weight in (("coverage_ledger.py", 100_000), ("approvals.py", 10_000), ("wake.py", 1_000)):
        if (root / filename).is_file():
            score += weight
    try:
        parts = [int(part) for part in (root / "VERSION").read_text(encoding="utf-8").strip().split(".")[:3]]
        while len(parts) < 3:
            parts.append(0)
        score += parts[0] * 1_000_000 + parts[1] * 1_000 + parts[2]
    except (OSError, ValueError):
        pass
    return score


def load_trace_runtime(here: Path | None = None) -> Path | None:
    """Import the best available private CLI package and return its directory."""
    base = here or Path(__file__).resolve()
    roots = [root for root in package_roots(base) if (root / "hook_lifecycle.py").is_file()]
    if not roots:
        return None
    # A project-local package wins, then the machine's shared runtime, then the newest copy found.
    shared = Path.home() / ".trace" / "runtime" / "trace_runtime"
    project = next((root for root in roots if ".trace" in root.parts and root != shared), None)
    root = project or (shared if shared in roots else max(roots, key=version_score))
    import_root = str(root.parent)
    if import_root not in sys.path:
        sys.path.insert(0, import_root)
    importlib.import_module("trace_runtime")
    return root
