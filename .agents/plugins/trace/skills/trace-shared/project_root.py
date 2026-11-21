"""Resolve any cwd (including linked git worktrees) to the Trace project root.

Linked worktrees of one repo share one `.trace/` on the primary checkout.
Never treat the global `~/.trace` index home as a project root.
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


def _home_trace() -> Path:
    return (Path.home() / ".trace").resolve()


def is_project_trace_dir(candidate: Path | str) -> bool:
    """True when candidate/.trace looks like project Trace state (not global index)."""
    root = Path(candidate).expanduser()
    try:
        root = root.resolve()
    except OSError:
        return False
    trace = root / ".trace"
    if not trace.is_dir():
        return False
    try:
        if trace.resolve() == _home_trace():
            return False
    except OSError:
        return False
    # Prefer real project markers. An empty `memory/` or insights-only folder
    # (e.g. stray `~/projects/.trace`) must not capture descendant repos.
    if (trace / "preferences.json").is_file():
        return True
    if (trace / "opt-out").is_file():
        return True
    if (trace / "project-mode.json").is_file() or (trace / "suppressed-items.json").is_file():
        return True
    hooks = trace / "hooks"
    if hooks.is_dir() and any(hooks.iterdir()):
        return True
    memory = trace / "memory"
    if memory.is_dir() and any(memory.iterdir()):
        return True
    memory_log = trace / "memory.jsonl"
    if memory_log.is_file() and memory_log.stat().st_size > 0:
        return True
    return False


def trace_project_root(cwd: Path | str | None = None) -> Path:
    """Directory that owns Trace state for this working directory.

    Prefer an ancestor with a *project* `.trace/` (preferences/memory/hooks/opt-out).
    Otherwise map a linked worktree to the primary checkout. Fall back to cwd.
    Never returns a directory solely because `~/.trace` exists.
    """
    start = Path(cwd or Path.cwd()).expanduser().resolve()
    if not start.exists():
        return start

    for candidate in [start, *start.parents]:
        if is_project_trace_dir(candidate):
            return candidate
        if candidate.parent == candidate:
            break

    if _git(start, ["rev-parse", "--is-inside-work-tree"]).returncode == 0:
        primary = primary_worktree_path(start)
        if primary is not None:
            if is_project_trace_dir(primary):
                return primary
            return primary
        toplevel = _git(start, ["rev-parse", "--show-toplevel"])
        if toplevel.returncode == 0 and (toplevel.stdout or "").strip():
            return Path(toplevel.stdout.strip()).resolve()

    return start
