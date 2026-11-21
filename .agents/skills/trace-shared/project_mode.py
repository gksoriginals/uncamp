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
    """Walk up for a *project* Trace folder — not the global `~/.trace` index home."""
    cur = Path(start).expanduser().resolve()
    if cur.is_file():
        cur = cur.parent
    home_trace = (Path.home() / ".trace").resolve()
    for _ in range(64):
        prefs_file = cur / prefs.PREFS_REL
        mode_file = cur / MODE_REL
        trace_dir = cur / ".trace"
        if prefs_file.is_file() or mode_file.is_file():
            return cur
        # Project-local markers only. `~/.trace` holds the global index, not project mode.
        if trace_dir.is_dir() and trace_dir.resolve() != home_trace:
            if (
                (trace_dir / "memory").is_dir()
                or (trace_dir / "opt-out").is_file()
                or (trace_dir / "hooks").is_dir()
                or (trace_dir / "preferences.json").is_file()
            ):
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
