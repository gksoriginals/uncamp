"""Resolve a session command against its current host or headless process."""
from __future__ import annotations

import sys
from pathlib import Path

from .health import open_session
from .project_root import trace_project_root
from .project_scope import skills_may_act
from .session_contract import session_file
from .session_identity import cli_identity
from .workloads import list_processes

LATE_WARNING = "Warning: Trace session opened late (late_open: true). Health is partial."


def resolve(project_root: Path, requested: str | None):
    root = trace_project_root(project_root)
    if not skills_may_act(root):
        raise ValueError("Project is not Trace-configured or is opted out")
    rows = list_processes()
    identifier, aliases, anchor = cli_identity(root, requested, rows)
    return root, identifier, aliases, anchor, rows


def ensure_window(root, identifier, anchor, rows, *, project_id=None, agent="unknown", cache_paths=None):
    missing = not session_file(root, identifier).is_file()
    document = open_session(root, session_id=identifier, project_id=project_id or root.name,
                            agent=agent, cache_paths=cache_paths, late_open=True,
                            host_anchor=anchor, require_host_link=True, process_rows=rows)
    if missing and document.get("late_open"):
        print(LATE_WARNING, file=sys.stderr)
    return document
