"""Linked-worktree removal: safety checks, Trash, then git worktree prune.

Never uses `git worktree remove` or permanent `rm` (ADR-0009 / ADR-0052).
General move_to_trash still refuses linked worktrees; this helper is the enact path.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .project_root import primary_worktree_path, trace_project_root
from .safety import fingerprint, is_never_delete, is_trace_state
from .trash_guards import is_linked_worktree_path


class WorktreeTrashError(ValueError):
    pass


def _git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _resolved(path: Path | str) -> Path:
    return Path(path).expanduser().resolve()


def _processes_using(path: Path) -> list[str]:
    """Best-effort: pids with cwd under path. Empty means none found (not proof of idle)."""
    try:
        completed = subprocess.run(
            ["lsof", "-Fpc", "+D", str(path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if completed.returncode not in (0, 1):
        return []
    hits: list[str] = []
    pid = ""
    cmd = ""
    for line in completed.stdout.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("c"):
            cmd = line[1:]
            if pid:
                hits.append(f"{pid}:{cmd}")
            pid, cmd = "", ""
    return hits[:20]


def assess_linked_worktree(
    worktree_path: Path | str,
    *,
    project_root: Path | str | None = None,
) -> dict[str, Any]:
    """Run ADR-0009-style checks. Does not Trash."""
    wt = _resolved(worktree_path)
    primary = trace_project_root(project_root or wt)
    if not wt.exists():
        return {"ok": False, "reason": "missing", "worktree": str(wt), "primary": str(primary)}
    if is_trace_state(wt) or is_never_delete(wt):
        return {"ok": False, "reason": "never-delete", "worktree": str(wt), "primary": str(primary)}
    listed_primary = primary_worktree_path(primary) or primary
    if wt == listed_primary.resolve():
        return {"ok": False, "reason": "primary-checkout", "worktree": str(wt), "primary": str(primary)}
    if not is_linked_worktree_path(wt, listed_primary):
        return {
            "ok": False,
            "reason": "not-linked-worktree",
            "worktree": str(wt),
            "primary": str(primary),
        }
    status = _git(wt, ["status", "--porcelain"])
    dirty = bool((status.stdout or "").strip()) if status.returncode == 0 else True
    in_use = _processes_using(wt)
    # Unique ignored: files present only in worktree (best-effort sample).
    unique_ignored: list[str] = []
    ignored = _git(wt, ["ls-files", "--others", "--ignored", "--exclude-standard"])
    if ignored.returncode == 0:
        for rel in (ignored.stdout or "").splitlines()[:50]:
            rel = rel.strip()
            if not rel:
                continue
            other = listed_primary / rel
            here = wt / rel
            if here.exists() and not other.exists():
                unique_ignored.append(rel)
    fingerprint_now = fingerprint(wt)
    blockers: list[str] = []
    if dirty:
        blockers.append("worktree-dirty")
    if in_use:
        blockers.append("worktree-in-use")
    if unique_ignored:
        blockers.append("worktree-unique-ignored")
    return {
        "ok": len(blockers) == 0,
        "reason": None if not blockers else ",".join(blockers),
        "blockers": blockers,
        "worktree": str(wt),
        "primary": str(listed_primary.resolve()),
        "dirty": dirty,
        "in_use": in_use,
        "unique_ignored": unique_ignored[:20],
        "fingerprint": fingerprint_now,
        "note": (
            "Merged-into-origin is not auto-proven here; agent must confirm merge "
            "before --enact. Refuse dirty / in-use / unique-ignored."
        ),
    }


def trash_linked_worktree(
    worktree_path: Path | str,
    *,
    project_root: Path | str | None = None,
    expected_fingerprint: str,
    consent: bool,
    force_blockers: bool = False,
    mode: str = "macos",
) -> dict[str, Any]:
    """Trash a linked worktree after checks, then `git worktree prune`."""
    if not consent:
        raise WorktreeTrashError("not consented")
    assessment = assess_linked_worktree(worktree_path, project_root=project_root)
    if not assessment.get("ok") and not force_blockers:
        raise WorktreeTrashError(assessment.get("reason") or "blocked")
    wt = Path(assessment["worktree"])
    primary = Path(assessment["primary"])
    if fingerprint(wt) != expected_fingerprint:
        raise WorktreeTrashError("fingerprint-mismatch")
    if mode == "macos":
        if sys.platform != "darwin":
            raise WorktreeTrashError("macOS Trash unavailable on this host")
        script = """import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1])
var destination: NSURL?
try FileManager.default.trashItem(at: url, resultingItemURL: &destination)
print(destination?.path ?? "")
"""
        completed = subprocess.run(
            ["swift", "-", str(wt)],
            input=script,
            text=True,
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0 or not completed.stdout.strip():
            raise WorktreeTrashError("macOS Trash move failed: " + completed.stderr.strip())
        dest = completed.stdout.strip()
    elif mode == "eval":
        dest_root = primary / "trace-out" / "trash-worktrees"
        dest_root.mkdir(parents=True, exist_ok=True)
        dest_path = dest_root / wt.name
        if dest_path.exists():
            raise WorktreeTrashError("trash destination exists")
        shutil.move(str(wt), str(dest_path))
        dest = str(dest_path)
    else:
        raise WorktreeTrashError("unknown Trash mode")
    prune = _git(primary, ["worktree", "prune"])
    return {
        "ok": True,
        "worktree": str(wt),
        "primary": str(primary),
        "trash": dest,
        "prune_ok": prune.returncode == 0,
        "prune_stderr": (prune.stderr or "").strip(),
        "assessment": assessment,
    }
