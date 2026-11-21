"""Trash boundary: move only exact consented paths; never permanent delete."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .project_mode import refuse_trash_if_record_only
from .safety import fingerprint, is_never_delete, is_trace_state
from .suppressions import refuse_trash_if_suppressed
from .trash_guards import (
    git_path_is_tracked_or_dirty,
    is_linked_worktree_path,
    path_inside_project,
)


class TrashError(ValueError):
    pass


def move_to_trash(
    workspace: Path,
    relative_path: str,
    *,
    consent: list[str],
    protected: list[str] | None = None,
    trash_root: Path | None = None,
    expected_fingerprint: str | None = None,
    mode: str = "eval",
    enforce_project_mode: bool = True,
    enforce_git_guards: bool = True,
    never_touch: list[str] | None = None,
) -> Path:
    """Move one relative path into trash_root if it is exactly consented and not protected.

    When expected_fingerprint is set, re-check identity immediately before the move.
    Discovery project mode refuses every Trash (not only worktrees).
    Linked worktrees and tracked git sources are refused so the coding agent enacts
    them (same reason codes as the app TrashService).
    """
    if relative_path not in consent:
        raise TrashError(f"not consented: {relative_path}")
    if relative_path in (protected or []):
        raise TrashError(f"protected: {relative_path}")
    source = workspace / relative_path
    if not source.exists():
        raise TrashError(f"missing: {relative_path}")
    if enforce_git_guards and not path_inside_project(source, workspace):
        raise TrashError(f"outside-selected-project: {relative_path}")
    if enforce_project_mode:
        try:
            refuse_trash_if_record_only(workspace)
        except ValueError as exc:
            raise TrashError(str(exc)) from exc
    try:
        refuse_trash_if_suppressed(workspace, relative_path=relative_path)
    except ValueError as exc:
        raise TrashError(str(exc)) from exc
    if is_trace_state(source):
        raise TrashError(f"trace-state: {relative_path}")
    if is_never_delete(source, never_touch=never_touch):
        raise TrashError(f"never-delete: {relative_path}")
    if enforce_git_guards and is_linked_worktree_path(source, workspace):
        raise TrashError(f"linked-worktree-agent-enact: {relative_path}")
    if enforce_git_guards and git_path_is_tracked_or_dirty(source, workspace):
        raise TrashError(f"tracked-or-dirty-source: {relative_path}")
    if expected_fingerprint is not None and fingerprint(source) != expected_fingerprint:
        raise TrashError(f"fingerprint-mismatch: {relative_path}")
    if mode == "macos":
        if sys.platform != "darwin":
            raise TrashError("macOS Trash unavailable on this host")
        script = '''import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1])
var destination: NSURL?
try FileManager.default.trashItem(at: url, resultingItemURL: &destination)
print(destination?.path ?? "")
'''
        completed = subprocess.run(["swift", "-", str(source)], input=script,
                                   text=True, capture_output=True, check=False)
        if completed.returncode != 0 or not completed.stdout.strip():
            raise TrashError("macOS Trash move failed: " + completed.stderr.strip())
        return Path(completed.stdout.strip())
    if mode != "eval":
        raise TrashError("unknown Trash mode")
    dest_root = trash_root or (workspace / "trace-out" / "trash")
    dest = dest_root / relative_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise TrashError(f"trash destination exists: {relative_path}")
    shutil.move(str(source), str(dest))
    return dest
