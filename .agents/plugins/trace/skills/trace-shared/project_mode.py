"""Per-project Discovery vs Full mode (app writes; skills read).

Discovery: investigate and write Item / Actions only — never Trash
anything (builds, caches, worktrees, scratch, or otherwise). Ask in-harness when unsure.

Full: same investigation, plus Trash after explicit consent and safety rechecks.
Deferred Decide-later notes are optional; harness ask is primary.

Canonical store: `.trace/preferences.json` (legacy `.trace/project-mode.json` migrated on read).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from . import preferences as prefs

Mode = Literal["discovery", "full"]
MODE_REL = prefs.LEGACY_MODE_REL  # legacy path still used as a discovery marker
VALID = prefs.VALID_MODES


def mode_path(project_root: Path | str) -> Path:
    """Legacy path; preferences.json is authoritative after migrate."""
    return Path(project_root).expanduser() / MODE_REL


def find_project_root(start: Path | str) -> Path | None:
    """Walk up for a *project* Trace folder — not the global `~/.trace` index home.

    Uses the same markers as `project_root.is_project_trace_dir` (ADR-0052).
    """
    from .project_root import is_project_trace_dir

    cur = Path(start).expanduser().resolve()
    if cur.is_file():
        cur = cur.parent
    for _ in range(64):
        if is_project_trace_dir(cur):
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def read_mode(project_root: Path | str) -> Mode:
    return prefs.read_mode(project_root)


def write_mode(project_root: Path | str, mode: Mode) -> Path:
    return prefs.write_mode(project_root, mode)


def allows_cleanup(project_root: Path | str) -> bool:
    """False in Discovery: no Trash of any project-work storage."""
    return read_mode(project_root) == "full"


def refuse_trash_if_discovery(start: Path | str) -> None:
    """Raise ValueError when the enclosing project is in Discovery mode."""
    root = find_project_root(start)
    if root is None:
        return
    if not allows_cleanup(root):
        raise ValueError("discovery-only: project mode forbids Trash; record Item/Actions only")
