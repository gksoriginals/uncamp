"""Linked-worktree removal: safety checks, Trash, then git worktree prune.

Never uses `git worktree remove` or permanent `rm` (ADR-0009 / ADR-0052 / ADR-0056).
General move_to_trash still refuses linked worktrees; this helper is the enact path.
"""

from __future__ import annotations

import hashlib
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


_SECRET_NAME_HINTS = (".env", ".pem", ".key", "credentials", "secrets", "id_rsa", "id_ed25519")
_IGNORED_SAMPLE_CAP = 400


def _git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _resolved(path: Path | str) -> Path:
    return Path(path).expanduser().resolve()


def _file_digest(path: Path, *, limit: int = 256 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        remaining = limit
        while remaining > 0:
            chunk = handle.read(min(65536, remaining))
            if not chunk:
                break
            digest.update(chunk)
            remaining -= len(chunk)
    try:
        digest.update(str(path.stat().st_size).encode())
    except OSError:
        pass
    return digest.hexdigest()


def _processes_using(path: Path) -> tuple[list[str], str]:
    """Return (hits, status) where status is none|found|unknown."""
    try:
        completed = subprocess.run(
            ["lsof", "-Fpc", "+D", str(path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return [], "unknown"
    except OSError:
        return [], "unknown"
    if completed.returncode not in (0, 1):
        return [], "unknown"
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
    if hits:
        return hits[:20], "found"
    return [], "none"


def _unpushed_commits(wt: Path, primary: Path) -> dict[str, Any]:
    """Best-effort: commits in this worktree not on the fetched remote default."""
    remotes = _git(primary, ["remote"])
    if remotes.returncode != 0 or not (remotes.stdout or "").strip():
        # Local-only repo: nothing to push against.
        return {"status": "n/a", "compare": None, "count": 0}
    remote_head = _git(primary, ["rev-parse", "--abbrev-ref", "origin/HEAD"])
    default_ref = "origin/main"
    if remote_head.returncode == 0 and (remote_head.stdout or "").strip():
        line = remote_head.stdout.strip()
        if "origin/" in line:
            default_ref = "origin/" + line.split("origin/", 1)[-1]
    upstream = _git(wt, ["rev-parse", "--abbrev-ref", "@{upstream}"])
    compare = (upstream.stdout or "").strip() if upstream.returncode == 0 else default_ref
    listed = _git(wt, ["rev-list", "--count", f"{compare}..HEAD"])
    if listed.returncode != 0:
        return {"status": "unknown", "compare": compare, "count": None, "stderr": (listed.stderr or "")[:300]}
    try:
        count = int((listed.stdout or "0").strip() or "0")
    except ValueError:
        return {"status": "unknown", "compare": compare, "count": None}
    return {"status": "unpushed" if count > 0 else "ok", "compare": compare, "count": count}


def _unique_ignored(wt: Path, primary: Path) -> list[str]:
    """Ignored paths unique by absence *or* content vs primary (not existence alone)."""
    ignored = _git(wt, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"])
    if ignored.returncode != 0:
        return []
    rels = [r for r in (ignored.stdout or "").split("\0") if r.strip()]
    # Prefer secrets / env files first so the sample cap still catches them.
    def rank(rel: str) -> tuple[int, str]:
        name = Path(rel).name.lower()
        secret = 0 if any(h in name for h in _SECRET_NAME_HINTS) else 1
        return (secret, rel)

    rels = sorted(set(rels), key=rank)
    unique: list[str] = []
    for rel in rels:
        if len(unique) >= _IGNORED_SAMPLE_CAP:
            break
        here = wt / rel
        other = primary / rel
        if not here.exists():
            continue
        if not other.exists():
            unique.append(rel)
            continue
        if here.is_file() and other.is_file():
            try:
                if _file_digest(here) != _file_digest(other):
                    unique.append(rel)
            except OSError:
                unique.append(rel)
    return unique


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
    in_use, in_use_status = _processes_using(wt)
    unique_ignored = _unique_ignored(wt, listed_primary.resolve())
    unpushed = _unpushed_commits(wt, listed_primary.resolve())
    fingerprint_now = fingerprint(wt)
    blockers: list[str] = []
    if dirty:
        blockers.append("worktree-dirty")
    if in_use_status == "found":
        blockers.append("worktree-in-use")
    elif in_use_status == "unknown":
        blockers.append("worktree-in-use-unknown")
    if unique_ignored:
        blockers.append("worktree-unique-ignored")
    if unpushed.get("status") == "unpushed":
        blockers.append("worktree-unpushed")
    elif unpushed.get("status") == "unknown":
        blockers.append("worktree-unpushed-unknown")
    return {
        "ok": len(blockers) == 0,
        "reason": None if not blockers else ",".join(blockers),
        "blockers": blockers,
        "worktree": str(wt),
        "primary": str(listed_primary.resolve()),
        "dirty": dirty,
        "in_use": in_use,
        "in_use_status": in_use_status,
        "unique_ignored": unique_ignored[:40],
        "unpushed": unpushed,
        "fingerprint": fingerprint_now,
        "note": (
            "Unknown consumer/unpushed status blocks by default. "
            "Unique ignored compares content with the primary, not path existence alone. "
            "Refuse dirty / in-use / unique-ignored / unpushed (and unknowns)."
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
