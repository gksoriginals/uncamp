"""Project root resolution, registration and configuration checks."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import (
    atomic_write_text,
    dump_frontmatter,
    exclusive_lock,
    load_frontmatter,
    SchemaError,
    validate_index,
)


# Resolve any cwd (including linked git worktrees) to the Trace project root.
#
# Linked worktrees of one repo share one `.trace/` on the primary checkout.
# Never treat the global `~/.trace` index home as a project root.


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
    return (Path.home() / ".uncamp").resolve()


def is_project_trace_dir(candidate: Path | str) -> bool:
    """True when candidate/.trace looks like project Trace state (not global index)."""
    root = Path(candidate).expanduser()
    try:
        root = root.resolve()
    except OSError:
        return False
    trace = root / ".uncamp"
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


# Skill-maintained project index (`~/.trace/index.md` by default).

def default_index_path(trace_home: Path | str | None = None) -> Path:
    if trace_home is not None:
        root = Path(trace_home).expanduser()
    else:
        env = os.environ.get("UNCAMP_HOME")
        root = Path(env).expanduser() if env else Path.home() / ".uncamp"
    # Prefer md; fall back to legacy json if present and md missing
    md = root / "index.md"
    legacy = root / "index.json"
    if md.is_file() or not legacy.is_file():
        return md
    return legacy


def load_index(path: Path | str) -> dict:
    path = Path(path).expanduser()
    if not path.is_file():
        return {"schema_version": 1, "projects": []}
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json" or text.lstrip().startswith("{"):
        document = json.loads(text)
    else:
        meta, body = load_frontmatter(text)
        projects_raw = meta.get("projects")
        if projects_raw is None:
            # body may contain a JSON projects block
            body = body.strip()
            if body.startswith("```"):
                body = body.strip("`").removeprefix("json").strip()
            projects_raw = json.loads(body) if body else []
        document = {
            "schema_version": int(meta.get("schema_version") or 1),
            "projects": projects_raw if isinstance(projects_raw, list) else [],
        }
    # Normalize memory_dir onto memory_log for validate_index
    for project in document.get("projects") or []:
        if project.get("memory_dir") and not project.get("memory_log"):
            project["memory_log"] = project["memory_dir"]
    return validate_index(document)


def _is_user_index(path: Path) -> bool:
    env = os.environ.get("UNCAMP_HOME")
    root = Path(env).expanduser() if env else Path.home() / ".uncamp"
    try:
        return path.expanduser().resolve() == (root / "index.md").resolve()
    except OSError:
        return False


def upsert_project(
    index_path: Path | str,
    *,
    project_id: str,
    memory_log: Path | str | None = None,
    memory_dir: Path | str | None = None,
    display_name: str | None = None,
    roots: list[str] | None = None,
    opt_out: bool = False,
    updated_at: str | None = None,
) -> dict:
    if not project_id or not str(project_id).strip():
        raise SchemaError("project_id must be a non-empty string")
    mem_path = memory_dir or memory_log
    if mem_path is None:
        raise SchemaError("memory_dir or memory_log is required")
    memory_path = str(Path(mem_path).expanduser().resolve())
    path = Path(index_path).expanduser()
    # Always write markdown index going forward
    if path.suffix == ".json":
        path = path.with_suffix(".md")
    root_list = list(roots or [])
    ephemeral = bool(root_list) and all(is_ephemeral_root(root) for root in root_list)
    # Throwaway clones must not land in the user index. Explicit test indexes still record them.
    if ephemeral and _is_user_index(path):
        return load_index(path if path.is_file() else index_path)
    with exclusive_lock(path):
        return _upsert_locked(
            path,
            index_path=index_path,
            project_id=project_id,
            memory_path=memory_path,
            display_name=display_name,
            roots=roots,
            root_list=root_list,
            ephemeral=ephemeral,
            opt_out=opt_out,
            updated_at=updated_at,
        )


def _upsert_locked(
    path: Path,
    *,
    index_path: Path | str,
    project_id: str,
    memory_path: str,
    display_name: str | None,
    roots: list[str] | None,
    root_list: list[str],
    ephemeral: bool,
    opt_out: bool,
    updated_at: str | None,
) -> dict:
    document = load_index(path if path.is_file() else index_path)
    projects: list[dict[str, Any]] = list(document.get("projects") or [])
    row = {
        "id": project_id,
        "display_name": display_name or (Path(roots[0]).name if roots and roots[0] else project_id),
        "roots": list(roots or []),
        "memory_dir": memory_path,
        "memory_log": memory_path,  # compat for validators/readers
        "opt_out": bool(opt_out),
        "ephemeral": ephemeral,
        "updated_at": updated_at or datetime.now(timezone.utc).isoformat(),
    }
    if not ephemeral:
        row.pop("ephemeral", None)
    replaced = False
    for i, existing in enumerate(projects):
        if existing.get("id") == project_id:
            merged = dict(existing)
            merged.update(row)
            if not ephemeral:
                merged.pop("ephemeral", None)
            if roots is None and "roots" in existing:
                merged["roots"] = existing["roots"]
            projects[i] = merged
            replaced = True
            break
    if not replaced:
        projects.append(row)
    # Older installers and direct project registration used different IDs for
    # the same checkout. Keep the row addressed by this upsert and fold any
    # exact-root duplicates into it so the user index has one project entry.
    compacted: list[dict[str, Any]] = []
    positions: dict[tuple[str, ...], int] = {}
    identity_fields = {
        "id", "display_name", "roots", "memory_dir", "memory_log",
        "opt_out", "ephemeral", "updated_at",
    }
    for candidate in projects:
        candidate_roots = candidate.get("roots") or []
        root_key = tuple(sorted({
            str(Path(value).expanduser().resolve()) for value in candidate_roots
        })) if candidate_roots else None
        if root_key is None or root_key not in positions:
            if root_key is not None:
                positions[root_key] = len(compacted)
            compacted.append(candidate)
            continue
        position = positions[root_key]
        current = compacted[position]
        if candidate.get("id") == project_id and current.get("id") != project_id:
            preferred, other = candidate, current
        else:
            preferred, other = current, candidate
        merged = dict(other)
        merged.update(preferred)
        for key, value in other.items():
            if key not in identity_fields:
                merged.setdefault(key, value)
        compacted[position] = merged
    projects = compacted
    document = {"schema_version": 1, "projects": projects}
    validate_index(document)
    meta = {"schema_version": 1, "projects": projects}
    body = (
        "Trace project index. Skills maintain this file. "
        "The app reads it; Home does not call a model to open.\n\n"
        "```json\n"
        + json.dumps(projects, indent=2, ensure_ascii=False)
        + "\n```\n"
    )
    atomic_write_text(path, dump_frontmatter(meta, body))
    return document


# Whether Trace skills may act in a project (configured / indexed only).
#
# Unconfigured trees must not get a surprise `.trace/` from whole-agent installs.
# Linked worktrees resolve to the primary Trace project root.

def is_opted_out(project_root: Path | str) -> bool:
    root = trace_project_root(project_root)
    return (root / ".uncamp" / "opt-out").is_file()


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
    from .preferences import load_preferences, preferences_path

    root = trace_project_root(project_root)
    path = preferences_path(root)
    if not path.is_file():
        return False
    prefs = load_preferences(root, migrate=False)
    return bool(prefs.get("configured", True))


def skills_may_act(project_root: Path | str, *, index_path: Path | str | None = None) -> bool:
    """Gate for trace-hygienic-setup / session-end / trace-memory-writer / trace skills."""
    root = trace_project_root(project_root)
    if is_opted_out(root):
        return False
    return is_locally_configured(root) or project_in_index(root, index_path=index_path)
