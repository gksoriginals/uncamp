"""Cheap find signals: facts only, no decide/Trash policy (ADR-0053).

Agents compare snapshots to notice new project-work storage. Never proposes,
never Trashes, never invents kind policy.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Well-known lockfile basenames for cheap change detection (facts only).
# Not a find taxonomy — SessionStart hashes these when git or the project root lists them.
LOCKFILE_NAMES = (
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "poetry.lock",
    "Pipfile.lock",
    "go.sum",
    "Gemfile.lock",
    "composer.lock",
    "bun.lockb",
    "Package.resolved",
)

# When sizing trees (full profile), do not recurse into VCS/Trace state.
# Dependency trees are left to the harness; cheap SessionStart never walks them.
SIZE_SKIP_DIR_NAMES = {
    ".git",
    ".trace",
}


def _run(cwd: Path, args: list[str], *, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _file_sha256(path: Path, *, limit: int = 256 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        remaining = limit
        while remaining > 0:
            chunk = handle.read(min(65536, remaining))
            if not chunk:
                break
            digest.update(chunk)
            remaining -= len(chunk)
    return digest.hexdigest()


def worktree_list(project_root: Path | str) -> list[dict[str, Any]]:
    root = Path(project_root).expanduser().resolve()
    proc = _run(root, ["git", "worktree", "list", "--porcelain"])
    if proc.returncode != 0:
        return []
    rows: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in (proc.stdout or "").splitlines():
        if line.startswith("worktree "):
            if current:
                rows.append(current)
            current = {"path": line[len("worktree ") :]}
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD ") :]
        elif line.startswith("branch "):
            current["branch"] = line[len("branch ") :]
        elif line == "bare":
            current["bare"] = True
        elif line == "detached":
            current["detached"] = True
    if current:
        rows.append(current)
    return rows


def _hash_lockfile(root: Path, rel: str) -> dict[str, str] | None:
    path = root / rel
    if not path.is_file():
        return None
    # Never treat Trace/VCS internals as project lockfile signals.
    if any(part in {".git", ".trace"} for part in Path(rel).parts):
        return None
    try:
        return {"path": rel, "sha256_prefix": _file_sha256(path)}
    except OSError:
        return None


def lockfile_hashes(project_root: Path | str, *, max_files: int = 40) -> list[dict[str, str]]:
    """Hash project lockfiles without walking the tree.

    Prefer `git ls-files` (ignore rules decide what belongs to the project). Also
    include top-level lockfiles (often untracked). Never rglob or invent a
    per-ecosystem skip list — SessionStart must stay cheap on any stack.
    """
    root = Path(project_root).expanduser().resolve()
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(rel: str) -> None:
        if len(found) >= max_files or rel in seen:
            return
        row = _hash_lockfile(root, rel)
        if row is None:
            return
        seen.add(rel)
        found.append(row)

    proc = _run(root, ["git", "ls-files", "-z"], timeout=10)
    if proc.returncode == 0:
        for rel in (proc.stdout or "").split("\0"):
            if not rel:
                continue
            if Path(rel).name in LOCKFILE_NAMES:
                add(rel.replace("\\", "/"))

    # Top-level only when git is absent or lockfiles are untracked — no tree walk.
    for name in LOCKFILE_NAMES:
        add(name)
    return found


def first_run_inventory_reason(*, worktree_count: int = 0) -> str:
    """What/why for an empty Item / Actions table — no folder taxonomy.

    The harness finds what exists (find_signals, tools, memories). Trace only
    states that inventory is required and independent of the current edit.
    """
    extra = ""
    if worktree_count > 0:
        extra = (
            f" Git reports {worktree_count} linked worktree"
            f"{'s' if worktree_count != 1 else ''}."
        )
    return (
        "Not about your current edit: this configured project has no Item / Actions yet. "
        "One-time inventory of existing project-work storage — use harness tools "
        f"(and find_signals); Trace does not prescribe folder names.{extra}"
    )


def inventory_work_from_signals(
    signals: dict[str, Any],
    *,
    project_root: Path | str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Facts the harness should consider recording when Item / Actions is empty.

    Built from find_signals (top folder sizes + linked worktrees) — not a
    hard-coded folder taxonomy. Paths are project-relative when possible.
    """
    root = Path(project_root).expanduser().resolve() if project_root else None
    work: list[dict[str, Any]] = []
    for row in signals.get("top_sizes") or []:
        path = str(row.get("path") or "").strip()
        if not path or path in {".", ".git", ".trace"}:
            continue
        try:
            nbytes = int(row.get("bytes") or 0)
        except (TypeError, ValueError):
            nbytes = 0
        work.append(
            {
                "path": path,
                "bytes": nbytes,
                "is_dir": bool(row.get("is_dir")),
                "source": "find_signals.top_sizes",
            }
        )
        if len(work) >= limit:
            break
    for row in signals.get("worktrees") or []:
        raw = str(row.get("path") or "").strip()
        if not raw:
            continue
        try:
            wt = Path(raw).expanduser().resolve()
        except OSError:
            continue
        if root is not None and wt == root:
            continue
        rel = str(wt)
        if root is not None:
            try:
                rel = str(wt.relative_to(root))
            except ValueError:
                rel = str(wt)
        if any(str(w.get("path")) == rel for w in work):
            continue
        work.append(
            {
                "path": rel,
                "bytes": None,
                "is_dir": True,
                "branch": row.get("branch"),
                "source": "find_signals.worktrees",
            }
        )
        if len(work) >= limit:
            break
    return work


def top_folder_sizes(
    project_root: Path | str,
    *,
    depth: int = 1,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Allocated size of immediate children (and optional second level). Facts only."""
    root = Path(project_root).expanduser().resolve()
    rows: list[dict[str, Any]] = []

    def size_of(path: Path) -> int:
        total = 0
        if path.is_file():
            try:
                return path.stat().st_size
            except OSError:
                return 0
        for child in path.rglob("*"):
            if child.is_file():
                try:
                    total += child.stat().st_size
                except OSError:
                    continue
        return total

    children = [p for p in root.iterdir() if p.name not in {".git", ".trace"}]
    for child in children:
        try:
            rows.append(
                {
                    "path": child.name,
                    "bytes": size_of(child),
                    "is_dir": child.is_dir(),
                }
            )
        except OSError:
            continue
        if depth >= 2 and child.is_dir() and child.name not in SIZE_SKIP_DIR_NAMES:
            for grand in list(child.iterdir())[:20]:
                try:
                    rows.append(
                        {
                            "path": f"{child.name}/{grand.name}",
                            "bytes": size_of(grand),
                            "is_dir": grand.is_dir(),
                        }
                    )
                except OSError:
                    continue
    rows.sort(key=lambda r: int(r.get("bytes") or 0), reverse=True)
    return rows[:limit]


def docker_system_df() -> dict[str, Any] | None:
    if not shutil.which("docker"):
        return {"available": False, "reason": "docker-not-on-path"}
    proc = _run(Path.cwd(), ["docker", "system", "df", "--format", "{{json .}}"], timeout=45)
    if proc.returncode != 0:
        return {"available": False, "reason": (proc.stderr or proc.stdout or "docker-df-failed")[:500]}
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    parsed: list[Any] = []
    for line in lines:
        try:
            parsed.append(json.loads(line))
        except json.JSONDecodeError:
            parsed.append({"raw": line})
    return {"available": True, "rows": parsed}


def collect_find_signals(
    project_root: Path | str,
    *,
    profile: str = "full",
) -> dict[str, Any]:
    """Gather find-signal facts.

    Profiles:
      full  — worktrees, lockfiles, folder sizes, docker df (for full_pass / --write)
      cheap — worktrees + lockfiles only (SessionStart wake; stays under hook timeouts)
    """
    root = Path(project_root).expanduser().resolve()
    mode = "cheap" if profile == "cheap" else "full"
    payload: dict[str, Any] = {
        "schema_version": 1,
        "kind": "find_signals",
        "profile": mode,
        "project_root": str(root),
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "worktrees": worktree_list(root),
        "lockfiles": lockfile_hashes(root),
        "note": "Facts only. Compare to a prior snapshot; do not treat as Trash consent.",
    }
    if mode == "full":
        payload["top_sizes"] = top_folder_sizes(root)
        payload["docker_system_df"] = docker_system_df()
    else:
        # Keep keys stable for diffs; empty sizes mean SessionStart does not gate on du.
        payload["top_sizes"] = []
        payload["docker_system_df"] = None
    return payload


def write_find_signals(
    project_root: Path | str,
    *,
    dest: Path | str | None = None,
    profile: str = "full",
) -> Path:
    root = Path(project_root).expanduser().resolve()
    payload = collect_find_signals(root, profile=profile)
    out = Path(dest) if dest else (root / ".trace" / "find-signals.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def evaluate_find_signals(
    project_root: Path | str,
    *,
    write_baseline: bool = True,
    refresh: bool = False,
    against: Path | str | None = None,
    profile: str = "full",
) -> dict[str, Any]:
    """Diff against the stored snapshot; optionally write baseline or refresh.

    Missing snapshot is never a wake delta (`changed` stays false). Callers that
    gate SessionStart must use this helper rather than re-implementing the rule.
    Use profile=\"cheap\" for SessionStart; \"full\" for full_pass / explicit --write.
    """
    root = Path(project_root).expanduser().resolve()
    snapshot_path = Path(against) if against else (root / ".trace" / "find-signals.json")
    previous = load_find_signals(snapshot_path)
    current = collect_find_signals(root, profile=profile)
    delta = diff_find_signals(current, previous)
    baseline_written = False
    refreshed = False
    path: Path | None = None
    if refresh:
        path = write_find_signals(root, dest=snapshot_path, profile=profile)
        refreshed = True
    elif write_baseline and delta.get("baseline_needed"):
        path = write_find_signals(root, dest=snapshot_path, profile=profile)
        baseline_written = True
    return {
        "schema_version": 1,
        "project_root": str(root),
        "profile": "cheap" if profile == "cheap" else "full",
        "changed": bool(delta.get("changed")),
        "baseline_needed": bool(delta.get("baseline_needed")),
        "baseline_written": baseline_written,
        "refreshed": refreshed,
        "path": str(path) if path else (str(snapshot_path) if snapshot_path.is_file() else None),
        "diff": delta,
        "current": current,
    }


def _lock_map(snapshot: dict[str, Any]) -> dict[str, str]:
    return {
        str(row.get("path")): str(row.get("sha256_prefix") or "")
        for row in (snapshot.get("lockfiles") or [])
        if row.get("path")
    }


def _worktree_paths(snapshot: dict[str, Any]) -> set[str]:
    return {str(row.get("path")) for row in (snapshot.get("worktrees") or []) if row.get("path")}


def _size_map(snapshot: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in snapshot.get("top_sizes") or []:
        path = row.get("path")
        if path is None:
            continue
        try:
            out[str(path)] = int(row.get("bytes") or 0)
        except (TypeError, ValueError):
            continue
    return out


def diff_find_signals(
    current: dict[str, Any],
    previous: dict[str, Any] | None,
    *,
    grow_bytes: int = 1024 * 1024,
) -> dict[str, Any]:
    """Compare two find-signal snapshots. Facts only — no Trash policy."""
    if not previous:
        # Missing snapshot is not a delta. Callers should write a baseline
        # (SessionStart / full_pass) so the next session can diff for real.
        return {
            "schema_version": 1,
            "kind": "find_signals_diff",
            "has_previous": False,
            "changed": False,
            "baseline_needed": True,
            "note": "No previous snapshot; write a baseline before treating signals as changed.",
        }
    cur_locks = _lock_map(current)
    prev_locks = _lock_map(previous)
    lock_added = sorted(set(cur_locks) - set(prev_locks))
    lock_removed = sorted(set(prev_locks) - set(cur_locks))
    lock_changed = sorted(
        path for path in set(cur_locks) & set(prev_locks) if cur_locks[path] != prev_locks[path]
    )
    cur_wt = _worktree_paths(current)
    prev_wt = _worktree_paths(previous)
    wt_added = sorted(cur_wt - prev_wt)
    wt_removed = sorted(prev_wt - cur_wt)
    cur_sizes = _size_map(current)
    prev_sizes = _size_map(previous)
    grown = sorted(
        {
            path
            for path in set(cur_sizes) & set(prev_sizes)
            if cur_sizes[path] - prev_sizes[path] >= grow_bytes
        }
    )
    new_large = sorted(
        path for path in set(cur_sizes) - set(prev_sizes) if cur_sizes[path] >= grow_bytes
    )
    changed = bool(lock_added or lock_removed or lock_changed or wt_added or wt_removed or grown or new_large)
    return {
        "schema_version": 1,
        "kind": "find_signals_diff",
        "has_previous": True,
        "changed": changed,
        "lockfiles_added": lock_added,
        "lockfiles_removed": lock_removed,
        "lockfiles_changed": lock_changed,
        "worktrees_added": wt_added,
        "worktrees_removed": wt_removed,
        "sizes_grown": grown,
        "sizes_new_large": new_large,
        "previous_captured_at": previous.get("captured_at"),
        "current_captured_at": current.get("captured_at"),
        "note": "Facts only. Unchanged snapshots can skip a cue-driven walk; never Trash consent.",
    }


def load_find_signals(path: Path | str) -> dict[str, Any] | None:
    p = Path(path)
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None
