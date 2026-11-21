"""Shared Trash pre-checks used by skills and (via trash_check.py) the app.

Keep reason codes stable: record-only (was discovery-only), never-delete, trace-state, suppressed,
fingerprint-mismatch, linked-worktree-agent-enact, tracked-or-dirty-source,
outside-selected-project, missing, not-consented.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def _resolved(path: Path | str) -> str:
    p = Path(path).expanduser()
    try:
        return str(p.resolve())
    except OSError:
        return str(p)


def is_linked_worktree_path(path: Path | str, project_root: Path | str) -> bool:
    """True when path is inside a linked worktree (not the primary checkout)."""
    root = _resolved(project_root)
    target = _resolved(path)
    try:
        completed = subprocess.run(
            ["git", "-C", root, "worktree", "list", "--porcelain"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    if completed.returncode != 0 or not completed.stdout.strip():
        return False
    trees: list[str] = []
    for line in completed.stdout.splitlines():
        if line.startswith("worktree "):
            trees.append(_resolved(line[len("worktree ") :]))
    for tree in trees[1:]:
        if target == tree or target.startswith(tree + "/"):
            return True
    return False


def git_path_is_tracked_or_dirty(path: Path | str, project_root: Path | str) -> bool:
    """True when git tracks the path (dirty or clean). Untracked builds are allowed."""
    root = _resolved(project_root)
    target = _resolved(path)
    if target == root:
        return True
    if not target.startswith(root + "/"):
        return False
    relative = target[len(root) + 1 :]
    try:
        tracked = subprocess.run(
            ["git", "-C", root, "ls-files", "--error-unmatch", "--", relative],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return tracked.returncode == 0


def path_inside_project(path: Path | str, project_root: Path | str) -> bool:
    root = _resolved(project_root)
    target = _resolved(path)
    if not root.startswith("/") or root in {"", "/"}:
        return False
    return target.startswith(root + "/") and target != root
