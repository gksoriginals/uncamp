"""Whether Trace skills may act in a project (configured / indexed only).

Unconfigured trees (e.g. example before Trace setup) must not get a surprise
`.trace/` from whole-agent skill installs.
"""

from __future__ import annotations

from pathlib import Path

from .index import default_index_path, load_index
from .preferences import preferences_path


def is_opted_out(project_root: Path | str) -> bool:
    return (Path(project_root).expanduser() / ".trace" / "opt-out").is_file()


def project_in_index(project_root: Path | str, *, index_path: Path | str | None = None) -> bool:
    root = Path(project_root).expanduser().resolve()
    document = load_index(index_path or default_index_path())
    for row in document.get("projects") or []:
        if row.get("opt_out"):
            continue
        for entry in row.get("roots") or []:
            try:
                if Path(entry).expanduser().resolve() == root:
                    return True
            except OSError:
                continue
    return False


def is_locally_configured(project_root: Path | str) -> bool:
    """True when Trace prefs exist and are not marked unconfigured."""
    path = preferences_path(project_root)
    if not path.is_file():
        return False
    from .preferences import load_preferences

    prefs = load_preferences(project_root, migrate=False)
    return bool(prefs.get("configured", True))


def skills_may_act(project_root: Path | str, *, index_path: Path | str | None = None) -> bool:
    """Gate for hygienic-setup / session-end / memory-writer / trace skills."""
    root = Path(project_root).expanduser()
    if is_opted_out(root):
        return False
    if project_in_index(root, index_path=index_path):
        return True
    return is_locally_configured(root)
