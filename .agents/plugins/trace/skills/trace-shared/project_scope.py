"""Whether Trace skills may act in a project (configured / indexed only).

Unconfigured trees must not get a surprise `.trace/` from whole-agent installs.
Linked worktrees resolve to the primary Trace project root.
"""

from __future__ import annotations

from pathlib import Path

from .index import default_index_path, load_index
from .preferences import preferences_path
from .project_root import trace_project_root


def is_opted_out(project_root: Path | str) -> bool:
    root = trace_project_root(project_root)
    return (root / ".trace" / "opt-out").is_file()


def project_in_index(project_root: Path | str, *, index_path: Path | str | None = None) -> bool:
    root = trace_project_root(project_root)
    document = load_index(index_path or default_index_path())
    for row in document.get("projects") or []:
        if row.get("opt_out"):
            continue
        for entry in row.get("roots") or []:
            try:
                if Path(entry).expanduser().resolve() == root:
                    return True
                # Linked worktree path listed? Treat as same project if resolves to root.
                if trace_project_root(entry) == root:
                    return True
            except OSError:
                continue
    return False


def is_locally_configured(project_root: Path | str) -> bool:
    root = trace_project_root(project_root)
    path = preferences_path(root)
    if not path.is_file():
        return False
    from .preferences import load_preferences

    prefs = load_preferences(root, migrate=False)
    return bool(prefs.get("configured", True))


def skills_may_act(project_root: Path | str, *, index_path: Path | str | None = None) -> bool:
    """Gate for hygienic-setup / session-end / memory-writer / trace skills."""
    root = trace_project_root(project_root)
    if is_opted_out(root):
        return False
    if project_in_index(root, index_path=index_path):
        return True
    return is_locally_configured(root)
