"""Storage facts, footprint snapshots, accounting and the recorded kind registry."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import (
    FOOTPRINT_CHEAP_DIRECTORY_ENTRIES,
    FOOTPRINT_ENTRY_TIMEOUT_SECONDS,
    START_FOOTPRINT_BUDGET_SECONDS,
    metric_off,
)
from .session import parse_stamp


# Optional project-storage facts snapshot; no decide/Trash policy (ADR-0053).
#
# The coding-agent harness may use these limited signals when they help. They are
# not a required discovery path or complete inventory. Never proposes, Trashes,
# or invents kind policy.

# Well-known lockfile basenames for cheap change detection (facts only).
# Not a find taxonomy — the optional cheap profile hashes these when listed by Git or the project root.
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
# Dependency trees are left to the harness; the optional cheap profile never walks them.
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
    per-ecosystem skip list — the optional cheap profile stays bounded on any stack.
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

    Profiles, selected explicitly by the harness:
      full  — worktrees, lockfiles, folder sizes, docker df
      cheap — worktrees + lockfiles only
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
        # Keep keys stable for diffs; empty sizes mean this profile does not run tree sizing.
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

    Missing snapshot is never a wake delta (`changed` stays false). The coding
    agent may use this helper when it chooses the optional snapshot shortcut.
    Use profile=\"cheap\" for a bounded snapshot; \"full\" for explicit inspection.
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
        # so a later explicit snapshot can compare changes.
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


def find_signals_main(argv: list[str] | None = None) -> int:
    import argparse

    from .project_root import skills_may_act, trace_project_root

    parser = argparse.ArgumentParser(description="Report optional project storage evidence.")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true", help="Write .trace/find-signals.json")
    parser.add_argument(
        "--diff",
        action="store_true",
        help="Compare a fresh snapshot to .trace/find-signals.json (or --against)",
    )
    parser.add_argument("--against", type=Path, default=None, help="Previous snapshot JSON path")
    parser.add_argument(
        "--profile",
        choices=("full", "cheap"),
        default="full",
        help="full includes sizes/docker; cheap is worktrees+lockfiles (SessionStart)",
    )
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    if args.diff:
        result = evaluate_find_signals(
            root,
            write_baseline=True,
            refresh=bool(args.write),
            against=args.against,
            profile=args.profile,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "project_root": result["project_root"],
                    "diff": result["diff"],
                    "current": result["current"],
                    "path": result.get("path"),
                    "baseline_written": result.get("baseline_written"),
                    "refreshed": result.get("refreshed"),
                },
                ensure_ascii=False,
            )
        )
        return 0
    if args.write:
        path = write_find_signals(root, profile=args.profile)
        print(json.dumps({"ok": True, "path": str(path), "project_root": str(root), "profile": args.profile}))
        return 0
    print(json.dumps(collect_find_signals(root, profile=args.profile), ensure_ascii=False))
    return 0



# Session footprint outside the project tree: shared caches and /tmp scratch.
#
# Point readings only. A directory we cannot measure stays a lower bound so the
# UI can show ≥ rather than a false zero.
#
# Cache roots are a measurement scope. On macOS that scope is the user cache
# root ``~/Library/Caches`` when it exists, plus the XDG cache home
# (``$XDG_CACHE_HOME`` or ``~/.cache``) when it exists. Those are where the
# platform keeps caches. They are not a list of tools whose folders count.
# The agent reports any other paths for this session as ``cache_paths``.
#
# ``/tmp`` scratch is every direct child created or modified on or after the
# session start and owned by the current user. Names do not decide what counts.

def measurement_cache_roots(home: Path | None = None) -> list[Path]:
    """Platform cache roots that exist. Measurement scope, not a tool list.

    Included when present: ``~/Library/Caches`` (macOS user caches) and the
    XDG cache home (``$XDG_CACHE_HOME`` or ``~/.cache``). Missing roots are
    omitted. Tool folders such as an npm or pnpm cache are not added here;
    pass those for the session as ``cache_paths``.
    """
    root = Path(home or Path.home())
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    candidates = [
        root / "Library" / "Caches",
        Path(xdg).expanduser() if xdg else root / ".cache",
    ]
    found: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        try:
            if not path.is_dir():
                continue
            key = str(path.resolve())
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        found.append(path)
    return found


def _is_trace_state(path: Path) -> bool:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        resolved = path
    return ".trace" in resolved.parts


def cache_paths_from_json(data: Any) -> list[Path]:
    """Absolute paths from ``{"cache_paths": [...]}`` or a JSON list."""
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = data.get("cache_paths", [])
    else:
        raise ValueError("cache JSON must be an object or a list")
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError("cache_paths must be a list")
    paths: list[Path] = []
    for row in rows:
        if not isinstance(row, str) or not row.strip():
            raise ValueError("each cache path must be a non-empty string")
        path = Path(row).expanduser()
        if not path.is_absolute():
            raise ValueError("cache paths must be absolute")
        if _is_trace_state(path):
            continue
        paths.append(path)
    return paths


def merge_cache_paths(*groups: list[Path]) -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()
    for group in groups:
        for path in group:
            if _is_trace_state(path):
                continue
            try:
                key = str(path.expanduser().resolve())
            except OSError:
                key = str(path.expanduser())
            if key in seen:
                continue
            seen.add(key)
            found.append(path.expanduser())
    return found


def default_tmp_dirs() -> list[Path]:
    found: list[Path] = []
    for candidate in (Path("/tmp"), Path("/private/tmp")):
        if candidate.is_dir():
            resolved = candidate.resolve()
            if resolved not in found:
                found.append(resolved)
    return found


def measure_tree(path: Path, *, timeout: float = 2.0) -> int | None:
    """Return size in bytes, or None when the reading is unknown."""
    try:
        path.lstat()
    except FileNotFoundError:
        return 0
    except OSError:
        return None
    try:
        out = subprocess.check_output(
            ["du", "-sk", str(path)],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    token = out.strip().split()
    if not token:
        return None
    try:
        return int(token[0]) * 1024
    except ValueError:
        return None


def _entry_epoch(path: Path) -> float | None:
    try:
        st = path.lstat()
    except OSError:
        return None
    if st.st_uid != os.getuid():
        return None
    latest = max(st.st_mtime, st.st_ctime)
    birth = getattr(st, "st_birthtime", None)
    if isinstance(birth, (int, float)):
        latest = max(latest, float(birth))
    return latest


def touched_on_or_after(path: Path, session_started_at: str) -> bool:
    """True when the entry was created or modified on or after session start."""
    cutoff = parse_stamp(session_started_at)
    if cutoff is None:
        return False
    latest = _entry_epoch(path)
    if latest is None:
        return False
    return latest >= cutoff.timestamp()


def _child_size(child: Path, *, timeout: float) -> int | None:
    try:
        if child.is_symlink():
            return child.lstat().st_size
    except OSError:
        return None
    measured = measure_tree(child, timeout=timeout)
    if measured is None and child.is_file():
        try:
            return child.stat().st_size
        except OSError:
            return None
    return measured


def _tmp_children(tmp_dirs: list[Path] | None) -> list[Path]:
    children: list[Path] = []
    for root in tmp_dirs if tmp_dirs is not None else default_tmp_dirs():
        if not root.is_dir():
            continue
        try:
            kids = list(root.iterdir())
        except OSError:
            continue
        children.extend(kids)
    return children


def snapshot_scratch(
    tmp_dirs: list[Path] | None = None,
    *,
    session_started_at: str = "",
    session_ended_at: str = "",
    deadline: float | None = None,
    project: Path | None = None,
) -> dict[str, int | None]:
    """Sizes of direct tmp children created or modified on or after session start.

    Without a parseable session start there is no provenance cutoff, so the
    reading is empty. Names are not a filter.
    """
    if parse_stamp(session_started_at) is None:
        return {}
    sizes: dict[str, int | None] = {}
    end = parse_stamp(session_ended_at)
    for child in _tmp_children(tmp_dirs):
        if project is not None and _overlaps(child, project):
            continue
        if not touched_on_or_after(child, session_started_at):
            continue
        if end and (_entry_epoch(child) or 0) > end.timestamp():
            continue
        remaining = deadline - time.monotonic() if deadline is not None else FOOTPRINT_ENTRY_TIMEOUT_SECONDS
        sizes[str(child)] = _child_size(child, timeout=min(FOOTPRINT_ENTRY_TIMEOUT_SECONDS, remaining)) if remaining > 0 else None
    return sizes


def snapshot_tmp_baseline(
    tmp_dirs: list[Path] | None = None,
    *,
    budget_s: float = START_FOOTPRINT_BUDGET_SECONDS,
    project: Path | None = None,
) -> dict[str, int | None]:
    """Size of each direct tmp child at session start.

    This is the baseline a later scratch reading diffs against. It does not
    choose which names count. Children still unread when the budget runs out
    stay unknown.
    """
    deadline = time.monotonic() + budget_s
    sizes: dict[str, int | None] = {}
    for child in _tmp_children(tmp_dirs):
        if (project is not None and _overlaps(child, project)) or _entry_epoch(child) is None:
            continue
        if time.monotonic() >= deadline:
            sizes[str(child)] = None
            continue
        remaining = max(0.001, deadline - time.monotonic())
        sizes[str(child)] = _child_size(child, timeout=min(1.0, remaining))
    return sizes


def unmeasured(name: str, reason: str, **evidence) -> dict:
    return {"name": name, "status": "unmeasured", "reason": reason, "lower_bound": True, **evidence}


def _growth(name: str, start, end, **evidence) -> dict | None:
    if not isinstance(end, int):
        reason = end.get("reason") if isinstance(end, dict) else "Current byte size unavailable"
        return unmeasured(name, reason, **evidence)
    if not isinstance(start, int):
        if metric_off("disk_bytes", 0, end):
            reason = start.get("reason") if isinstance(start, dict) else "Starting byte size unavailable"
            return {"name": name, "status": "unknown_start", "reason": reason,
                    "observed_bytes": end, "lower_bound": True, **evidence}
        if isinstance(start, dict):
            return unmeasured(name, start["reason"], **evidence)
        return None
    if metric_off("disk_bytes", start, end):
        return {"name": name, "status": "measured", "bytes": end - start,
                "lower_bound": False, **evidence}
    return None


def footprint_report(parts: list[dict]) -> dict:
    measured = [part for part in parts if part["status"] == "measured"]
    unknown_start = [part for part in parts if part["status"] == "unknown_start"]
    unavailable = [part for part in parts if part["status"] == "unmeasured"]
    totals: dict[str, int] = {}
    nested: dict[str, int] = {}
    for part in measured:
        scope = part.get("included_in")
        if scope:
            nested[scope] = nested.get(scope, 0) + part["bytes"]
        else:
            totals[part["name"]] = part["bytes"]
    growth = sum(max(totals.get(path, 0), nested.get(path, 0)) for path in totals.keys() | nested.keys())
    return {"bytes": growth if measured or not (unknown_start or unavailable) else None,
            "measured_growth_bytes": growth if measured or not (unknown_start or unavailable) else None,
            "measured_growth": measured, "unknown_start": unknown_start, "unmeasured": unavailable,
            "lower_bound": bool(unknown_start or unavailable), "parts": parts}


def diff_footprint(before_caches, after_caches, before_scratch, after_scratch) -> dict:
    parts = []
    for name in sorted(before_caches.keys() | after_caches.keys()):
        start = before_caches.get(name)
        end = after_caches.get(name)
        if name in before_caches and start is None:
            start = unmeasured(name, "Starting cache size unavailable")
        part = _growth(name, start, end)
        if part:
            parts.append(part)
    for name, end in after_scratch.items():
        part = _growth(name, before_scratch.get(name), end, candidate=True,
                       evidence="Temporary entry was created or changed during the session")
        if part:
            parts.append(part)
    return footprint_report(parts)


def read_caches(paths: list[Path], *, deadline: float | None = None) -> dict[str, int | dict]:
    readings = {}
    for path in paths:
        remaining = deadline - time.monotonic() if deadline is not None else FOOTPRINT_ENTRY_TIMEOUT_SECONDS
        if remaining <= 0:
            readings[str(path)] = unmeasured(str(path), "Cache sizing budget exhausted")
            continue
        size = measure_tree(path, timeout=min(FOOTPRINT_ENTRY_TIMEOUT_SECONDS, remaining))
        readings[str(path)] = size if size is not None else unmeasured(str(path), "Cache size unreadable or timed out")
    return readings


def _overlaps(path: Path, project: Path) -> bool:
    return path == project or project in path.parents or path in project.parents


def _entry_marks(scopes: list[Path], project: Path, deadline: float) -> tuple[dict, list[dict]]:
    entries = {}
    unavailable = []
    for scope in scopes:
        try:
            with os.scandir(scope) as children:
                for child in children:
                    if time.monotonic() >= deadline:
                        unavailable.append(unmeasured(str(scope), "Footprint mark budget exhausted"))
                        break
                    path = Path(child.path)
                    if ".trace" in path.parts or _overlaps(path, project):
                        continue
                    try:
                        info = child.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    except OSError:
                        unavailable.append(unmeasured(str(path), "Entry metadata unavailable"))
                        continue
                    folder = stat.S_ISDIR(info.st_mode)
                    entries[str(path)] = {"mtime_ns": info.st_mtime_ns, "device": info.st_dev,
                                          "inode": info.st_ino, "directory": folder,
                                          "size": None if folder else info.st_blocks * 512}
        except FileNotFoundError:
            continue
        except OSError:
            unavailable.append(unmeasured(str(scope), "Directory entries unavailable"))
    return entries, unavailable


def _shallow_directory_mark(path: Path, deadline: float) -> tuple[int | None, dict]:
    """Read bounded child metadata. A fully observed flat directory has a cheap byte size."""
    children_mark = {}
    try:
        size = path.lstat().st_blocks * 512
        seen = set()
        flat = True
        with os.scandir(path) as children:
            for index, child in enumerate(children):
                if index >= FOOTPRINT_CHEAP_DIRECTORY_ENTRIES or time.monotonic() >= deadline:
                    return None, children_mark
                info = child.stat(follow_symlinks=False)
                children_mark[child.name] = info.st_mtime_ns
                if stat.S_ISDIR(info.st_mode):
                    flat = False
                key = info.st_dev, info.st_ino
                if key not in seen:
                    size += info.st_blocks * 512
                    seen.add(key)
        return (size if flat else None), children_mark
    except OSError:
        return None, children_mark


def footprint_mark(project: Path, platform_roots: list[Path], deadline: float) -> dict:
    scopes = list(dict.fromkeys(root.resolve() for root in [Path.home(), *platform_roots]))
    entries, unavailable = _entry_marks(scopes, project, deadline)
    for name, entry in entries.items():
        if time.monotonic() >= deadline:
            unavailable.append(unmeasured(str(project), "Starting entry size budget exhausted"))
            break
        if entry["directory"] and Path(name) not in scopes:
            entry["size"], entry["children"] = _shallow_directory_mark(Path(name), deadline)
    return {"scopes": [str(scope) for scope in scopes], "entries": entries, "unavailable": unavailable}


def changed_footprint(mark: dict, project: Path, started_at: str, ended_at: str,
                      cache_readings: dict, deadline: float, extra_scopes: list[Path]) -> list[dict]:
    """Size changed entries and retain the timestamp evidence and starting-size gaps."""
    start, end = parse_stamp(started_at), parse_stamp(ended_at)
    if not mark or not start or not end:
        return []
    start_ns, end_ns = int(start.timestamp() * 1e9), int(end.timestamp() * 1e9)
    scopes = list(dict.fromkeys([*(Path(scope) for scope in mark["scopes"]), *(p.resolve() for p in extra_scopes)]))
    after, unavailable = _entry_marks(scopes, project, deadline)
    parts = [*mark["unavailable"], *unavailable]
    caches = {Path(cache).resolve(): cache for cache in cache_readings}
    for name, now in after.items():
        old = mark["entries"].get(name)
        path = Path(name)
        if path in caches:
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            parts.append(unmeasured(name, "Footprint sizing budget exhausted"))
            break
        previous_stamp = old["mtime_ns"] if old else None
        observed_stamp = now["mtime_ns"]
        child_witness = None
        size = now["size"]
        if now["directory"]:
            size, children = _shallow_directory_mark(path, deadline)
            previous_children = old.get("children", {}) if old else {}
            for child, mtime in children.items():
                if start_ns <= mtime <= end_ns and previous_children.get(child) != mtime:
                    child_witness = str(path / child)
                    observed_stamp = mtime
                    break
        if not child_witness and (not start_ns <= observed_stamp <= end_ns or
                                 old and all(old[key] == now[key] for key in ("device", "inode", "mtime_ns"))):
            continue
        covering = next((cache for scope, cache in caches.items() if scope in path.parents), None)
        evidence = {"candidate": True, "mtime_before_ns": previous_stamp,
                    "mtime_after_ns": now["mtime_ns"], "evidence": "Entry mtime changed during the session"}
        if child_witness:
            evidence.update(evidence="A direct child's mtime changed during the session", witness=child_witness,
                            witness_mtime_ns=observed_stamp)
        if now["directory"] and size is None and time.monotonic() < deadline:
            size = measure_tree(path, timeout=min(deadline - time.monotonic(), FOOTPRINT_ENTRY_TIMEOUT_SECONDS))
        part = _growth(name, old["size"] if old else None, size, **evidence)
        if part:
            if covering and cache_readings[covering]:
                part["included_in"] = covering
            parts.append(part)
    return parts


def is_ephemeral_root(path: str) -> bool:
    try:
        resolved = str(Path(path).expanduser().resolve())
    except OSError:
        resolved = str(path)
    if resolved.startswith("/private/var/folders/"):
        resolved = "/var/folders/" + resolved.split("/var/folders/", 1)[1]
    for prefix in ("/tmp", "/private/tmp", "/var/folders"):
        if resolved == prefix or resolved.startswith(prefix + os.sep):
            return True
    return False


# Honest space accounting: moved-to-Trash ≠ free-space change (PRD / ADR-0053).

def allocated_bytes(path: Path | str) -> int | None:
    """Best-effort allocated size of a file or folder. None when unreadable."""
    root = Path(path).expanduser()
    if not root.exists():
        return None
    try:
        if root.is_file() or root.is_symlink():
            return root.stat().st_size
    except OSError:
        return None
    total = 0
    try:
        for child in root.rglob("*"):
            try:
                if child.is_file() and not child.is_symlink():
                    total += child.stat().st_size
            except OSError:
                continue
    except OSError:
        return None
    return total


def free_space_bytes(path: Path | str) -> int | None:
    """Filesystem free bytes for the volume containing path (None if unavailable)."""
    target = Path(path).expanduser()
    probe = target if target.exists() else target.parent
    try:
        usage = os.statvfs(probe)
    except OSError:
        return None
    return int(usage.f_bavail) * int(usage.f_frsize)


def account_after_trash(
    *,
    path_before: Path | str,
    allocated_before: int | None,
    free_before: int | None,
    free_after: int | None = None,
    volume_hint: Path | str | None = None,
) -> dict[str, Any]:
    """Build the three distinct numbers for a cleanup receipt.

    bytes_moved_to_trash: pre-move allocated size (what left the working set).
    free_space_delta_bytes: measured free-space change (often near 0 until Trash emptied /
    disk images compacted). Never treat moved bytes as freed.
    """
    free_after_val = free_after
    if free_after_val is None and free_before is not None:
        free_after_val = free_space_bytes(volume_hint or path_before)
    delta = None
    if free_before is not None and free_after_val is not None:
        delta = int(free_after_val) - int(free_before)
    return {
        "bytes_moved_to_trash": allocated_before,
        "free_space_before": free_before,
        "free_space_after": free_after_val,
        "free_space_delta_bytes": delta,
        "note": "Moved-to-Trash bytes are not measured free-space recovery.",
    }


# Per-project resource kinds for kind-scoped item memory (display + shared policy).

CATEGORY_REL = Path(".trace") / "categories.json"

# Allowlisted SF Symbol names (must stay in sync with Swift CategoryRegistry).
ALLOWED_SYMBOLS = frozenset(
    {
        "internaldrive",
        "hammer",
        "arrow.triangle.branch",
        "shippingbox",
        "cpu",
        "doc.text",
        "puzzlepiece",
        "app",
        "checkmark.seal",
        "folder",
        "cylinder.split.1x2",
        "gearshape",
        "tray.full",
    }
)

SEED: list[dict[str, str]] = [
    {"id": "caches", "title": "Caches", "symbol": "internaldrive"},
    {"id": "builds", "title": "Builds", "symbol": "hammer"},
    {"id": "worktrees", "title": "Worktrees", "symbol": "arrow.triangle.branch"},
    {"id": "containers", "title": "Containers", "symbol": "shippingbox"},
    {"id": "models", "title": "Models", "symbol": "cpu"},
    {"id": "data", "title": "Project data", "symbol": "doc.text"},
    {"id": "skills", "title": "Skills", "symbol": "puzzlepiece"},
    {"id": "apps", "title": "Apps", "symbol": "app"},
    {"id": "tests", "title": "Tests", "symbol": "checkmark.seal"},
    {"id": "other", "title": "Other", "symbol": "folder"},
]


def kind_location(kind_id: str) -> str:
    """Stable location for a kind-scoped item_instruction (not a filesystem path)."""
    return f"category:{kind_id}"


def is_kind_location(location: str | None) -> bool:
    return bool(location) and str(location).startswith("category:")


def kind_id_from_location(location: str) -> str | None:
    if not is_kind_location(location):
        return None
    return location.split(":", 1)[1].strip() or None


def categories_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / CATEGORY_REL


def load_categories(project_root: Path | str) -> list[dict[str, str]]:
    path = categories_path(project_root)
    by_id = {row["id"]: dict(row) for row in SEED}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        for row in data.get("categories") or []:
            if not isinstance(row, dict):
                continue
            cid = str(row.get("id") or "").strip()
            title = str(row.get("title") or cid).strip()
            symbol = str(row.get("symbol") or "folder").strip()
            if not cid:
                continue
            if symbol not in ALLOWED_SYMBOLS:
                symbol = "folder"
            by_id[cid] = {"id": cid, "title": title or cid, "symbol": symbol}
    return sorted(by_id.values(), key=lambda r: r["id"])


def save_categories(project_root: Path | str, categories: list[dict[str, str]]) -> Path:
    path = categories_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = []
    for row in categories:
        cid = str(row.get("id") or "").strip()
        if not cid:
            continue
        symbol = str(row.get("symbol") or "folder")
        if symbol not in ALLOWED_SYMBOLS:
            symbol = "folder"
        cleaned.append(
            {
                "id": cid,
                "title": str(row.get("title") or cid).strip() or cid,
                "symbol": symbol,
            }
        )
    payload = {"schema_version": 1, "categories": cleaned}
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def ensure_seed(project_root: Path | str) -> list[dict[str, str]]:
    rows = load_categories(project_root)
    path = categories_path(project_root)
    if not path.is_file():
        save_categories(project_root, rows)
    return rows


def upsert_category(
    project_root: Path | str, *, kind_id: str, title: str | None = None, symbol: str = "folder"
) -> dict[str, str]:
    rows = load_categories(project_root)
    symbol = symbol if symbol in ALLOWED_SYMBOLS else "folder"
    found = None
    for row in rows:
        if row["id"] == kind_id:
            row["title"] = title or row["title"]
            row["symbol"] = symbol
            found = row
            break
    if found is None:
        found = {"id": kind_id, "title": title or kind_id, "symbol": symbol}
        rows.append(found)
    save_categories(project_root, rows)
    return found


def recorded_kind(kind: str | None = None) -> str:
    """Display bucket for a kind the harness recorded. Missing stays ``other``.

    ``other`` groups an item that has no recorded kind. It does not mean the
    path was recognized, and it does not choose Trash, stop, or keep.
    """
    text = (kind or "").strip()
    return text or "other"


def suggest_kind(name: str = "", path: str = "", *, kind: str | None = None) -> str:
    """Kind comes from recorded Item / Actions, not from name or path text.

    ``name`` and ``path`` are accepted so older callers keep importing this
    function. They are ignored (ADR-0072).
    """
    del name, path
    return recorded_kind(kind)
