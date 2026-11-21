"""Resolve any cwd (including linked git worktrees) to the Trace project root.

Linked worktrees of one repo share one `.trace/` on the primary checkout.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def _git(cwd: Path, args: list[str], *, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def primary_worktree_path(repo_cwd: Path) -> Path | None:
    """Return the primary (first) worktree path for a git checkout, or None."""
    root = Path(repo_cwd).expanduser().resolve()
    proc = _git(root, ["worktree", "list", "--porcelain"])
    if proc.returncode != 0 or not (proc.stdout or "").strip():
        return None
    for line in proc.stdout.splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree ") :]).expanduser().resolve()
    return None


def trace_project_root(cwd: Path | str | None = None) -> Path:
    """Directory that owns Trace state for this working directory.

    Prefer an existing `.trace/` on this tree or an ancestor. Otherwise map a
    linked worktree to the primary checkout. Fall back to cwd.
    """
    start = Path(cwd or Path.cwd()).expanduser().resolve()
    if not start.exists():
        return start

    for candidate in [start, *start.parents]:
        if (candidate / ".trace").is_dir():
            return candidate
        if candidate.parent == candidate:
            break

    if _git(start, ["rev-parse", "--is-inside-work-tree"]).returncode == 0:
        primary = primary_worktree_path(start)
        if primary is not None:
            return primary
        toplevel = _git(start, ["rev-parse", "--show-toplevel"])
        if toplevel.returncode == 0 and (toplevel.stdout or "").strip():
            return Path(toplevel.stdout.strip()).resolve()

    return start
