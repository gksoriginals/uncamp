"""Trash moves with fingerprint, protected-path and git safety checks."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from .preferences import refuse_trash_if_record_only, refuse_trash_if_suppressed


# Conservative path guards shared by skills and the action boundary.

# Directional never-delete prefixes, extended per call with a never-touch list.
NEVER_DELETE_PREFIXES = (
    "/System",
    "/usr",
    "/bin",
    "/sbin",
    "/Library",
    "/private/var/db",
    "/Applications",
    "/opt/homebrew",
)

NEVER_DELETE_HOME_SUFFIXES = (
    "/Documents",
    "/Pictures",
    "/Movies",
    "/Music",
    "/Library/Mail",
    "/.ssh",
    "/.gnupg",
    "/.aws",
    "/.config/gcloud",
)


def is_trace_state(path: Path | str) -> bool:
    """True for Trace project state (`.trace/`) and the legacy Application Support store.

    This is a broad Trace-owned-state classification used by discovery too.
    Trash has a narrow, separate exception for exact descendants of project
    `.trace/tmp/`; durable records remain protected. Does not treat the global
    index home `~/.trace` specially beyond path shape.
    """
    raw = str(Path(path).expanduser())
    resolved = str(Path(path).expanduser().resolve()) if Path(path).expanduser().exists() else raw
    for candidate in (raw, resolved):
        parts = Path(candidate).parts
        if ".uncamp" in parts:
            return True
        # macOS app-only database / journals
        marker = "/Library/Application Support/Trace"
        if marker in candidate or candidate.endswith("Application Support/Trace"):
            return True
    return False


def is_trace_tmp(path: Path | str, project_root: Path | str) -> bool:
    """True only for descendants of this project's real `.trace/tmp` directory.

    Do not allow the tmp directory itself, a symlinked tmp directory outside
    the project, or a symlink inside tmp that resolves to durable Trace state.
    """
    root = _resolved(project_root)
    tmp_root = _resolved(Path(root) / ".uncamp" / "tmp")
    target = _resolved(path)
    expected_tmp_root = str(Path(root) / ".uncamp" / "tmp")
    return (
        tmp_root == expected_tmp_root
        and tmp_root.startswith(root.rstrip("/") + "/")
        and target.startswith(tmp_root.rstrip("/") + "/")
    )


def is_never_delete(
    path: Path | str,
    never_touch: list[str] | None = None,
    *,
    allow_trace_record: bool = False,
    trace_tmp_project_root: Path | str | None = None,
) -> bool:
    trace_tmp = trace_tmp_project_root is not None and is_trace_tmp(path, trace_tmp_project_root)
    if is_trace_state(path) and not (allow_trace_record or trace_tmp):
        return True
    raw = Path(path).expanduser()
    # Relative / non-absolute paths are refused (same as app TrashService).
    if not str(raw).startswith("/"):
        return True
    resolved = str(raw.resolve()) if raw.exists() else str(raw)
    if resolved == "/":
        return True
    for prefix in NEVER_DELETE_PREFIXES:
        if resolved == prefix or resolved.startswith(prefix + "/"):
            return True
    home = str(Path.home())
    if resolved == home:
        return True
    for suffix in NEVER_DELETE_HOME_SUFFIXES:
        protected = home + suffix
        if resolved == protected or resolved.startswith(protected + "/"):
            return True
    name = Path(resolved).name
    if (
        name == ".env"
        or name.endswith(".env")
        or name.startswith("id_")
        or name in {"credentials", "credentials.json"}
    ):
        return True
    for item in never_touch or []:
        item_path = str(Path(item).expanduser().resolve()) if Path(item).expanduser().exists() else str(
            Path(item).expanduser()
        )
        if resolved == item_path or resolved.startswith(item_path.rstrip("/") + "/"):
            return True
    return False


# Directory fingerprints sample children so a deep edit changes identity.
# Caps keep confirm-time checks bounded.
_DIR_FP_MAX_ENTRIES = 4096
_DIR_FP_SKIP_NAMES = {".git", ".uncamp", "node_modules", ".venv", "venv", "__pycache__"}


def _dir_content_digest(root: Path) -> str:
    """Sample up to N entries for detail, but always fold whole-tree totals.

    Edits past the sample cutoff still change entry count / total size / newest mtime.
    """
    digest = hashlib.sha256()
    sampled = 0
    entries_total = 0
    bytes_total = 0
    newest_mtime_ns = 0
    truncated = False
    try:
        entries = sorted(
            root.rglob("*"),
            key=lambda p: str(p.relative_to(root)).encode("utf-8", "surrogateescape"),
        )
    except OSError:
        return "unreadable"
    for child in entries:
        try:
            rel = child.relative_to(root)
        except ValueError:
            continue
        if any(part in _DIR_FP_SKIP_NAMES for part in rel.parts):
            continue
        try:
            st = child.lstat()
        except OSError:
            continue
        entries_total += 1
        if not (child.is_dir() and not child.is_symlink()):
            bytes_total += int(st.st_size)
        if st.st_mtime_ns > newest_mtime_ns:
            newest_mtime_ns = int(st.st_mtime_ns)
        if sampled >= _DIR_FP_MAX_ENTRIES:
            truncated = True
            continue
        kind = b"dir" if child.is_dir() and not child.is_symlink() else b"file"
        digest.update(b"|")
        digest.update(str(rel).encode("utf-8", "surrogateescape"))
        digest.update(b"|")
        digest.update(kind)
        digest.update(b"|")
        digest.update(str(st.st_size).encode())
        digest.update(b"|")
        digest.update(str(st.st_mtime_ns).encode())
        sampled += 1
    if truncated:
        digest.update(b"|truncated")
    digest.update(
        f"|entries:{entries_total}|bytes:{bytes_total}|newest:{newest_mtime_ns}|sampled:{sampled}".encode()
    )
    return digest.hexdigest()


def fingerprint(path: Path | str) -> str:
    """Stable identity for confirm-time re-check.

    Files: inode, size, mtime_ns, full content sha256.
    Directories: inode, mtime_ns, nlink, plus a bounded content digest of
    child relative paths / sizes / mtimes so deep edits invalidate consent.
    """
    p = Path(path)
    if not p.exists():
        return "missing"
    stat = p.stat()
    if p.is_dir():
        content = _dir_content_digest(p)
        return f"dir:{stat.st_ino}:{stat.st_mtime_ns}:{stat.st_nlink}:{content}"
    digest = hashlib.sha256()
    with p.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return f"file:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}:{digest.hexdigest()}"


def fingerprint_matches(path: Path | str, expected: str) -> bool:
    return fingerprint(path) == expected


# Shared Trash pre-checks.

def _resolved(path: Path | str) -> str:
    p = Path(path).expanduser()
    try:
        return str(p.resolve())
    except OSError:
        return str(p)


def is_linked_worktree_path(path: Path | str, project_root: Path | str) -> bool:
    """True when path is inside a linked worktree (not the primary checkout)."""
    root = _resolved(project_root)
    target = _resolved(path)
    try:
        completed = subprocess.run(
            ["git", "-C", root, "worktree", "list", "--porcelain"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    if completed.returncode != 0 or not completed.stdout.strip():
        return False
    trees: list[str] = []
    for line in completed.stdout.splitlines():
        if line.startswith("worktree "):
            trees.append(_resolved(line[len("worktree ") :]))
    for tree in trees[1:]:
        if target == tree or target.startswith(tree + "/"):
            return True
    return False


def git_path_is_tracked_or_dirty(path: Path | str, project_root: Path | str) -> bool:
    """True when git tracks the path (dirty or clean). Untracked builds are allowed."""
    root = _resolved(project_root)
    target = _resolved(path)
    if target == root:
        return True
    if not target.startswith(root + "/"):
        return False
    relative = target[len(root) + 1 :]
    try:
        tracked = subprocess.run(
            ["git", "-C", root, "ls-files", "--error-unmatch", "--", relative],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return tracked.returncode == 0


def path_inside_project(path: Path | str, project_root: Path | str) -> bool:
    root = _resolved(project_root)
    target = _resolved(path)
    if not root.startswith("/") or root in {"", "/"}:
        return False
    return target.startswith(root + "/") and target != root


# Trash boundary: move only exact consented paths; never permanent delete.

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
    research_authorized: bool = False,
    research_evidence_ids: list[str] | None = None,
    decision_reasoning: str | None = None,
    mode: str = "eval",
    enforce_project_mode: bool = True,
    enforce_git_guards: bool = True,
    never_touch: list[str] | None = None,
    allow_installed_metadata: bool = False,
    allow_installed_artifacts: list[str] | None = None,
    allow_trace_records: bool = False,
) -> Path:
    """Move one exact relative path to Trash after explicit user approval.

    Research evidence records the decision basis but never substitutes for user
    approval. Evidence does not bypass any generic scope or safety check.
    When expected_fingerprint is set, re-check identity immediately before the move.
    Discovery project mode refuses every Trash (not only worktrees).
    Linked worktrees and tracked git sources are refused so the coding agent enacts
    them (same reason codes as the app TrashService).
    """
    user_authorized = relative_path in consent
    research_ids = [str(value).strip() for value in (research_evidence_ids or []) if str(value).strip()]
    research_reason = (decision_reasoning or "").strip()
    if research_authorized and (not research_ids or not research_reason or not expected_fingerprint):
        raise TrashError("research authorization requires evidence ids, decision reasoning, and expected fingerprint")
    if not user_authorized:
        raise TrashError(f"explicit user approval required for exact retirement: {relative_path}")
    if relative_path in (protected or []):
        raise TrashError(f"protected: {relative_path}")
    source = workspace / relative_path
    if not source.exists() and not source.is_symlink():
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
    trace_record_names = {"sessions", "memory", "hook-queue.jsonl", "index.md", "decide-later.md",
                          "insights.md", "events.jsonl", "trash-ledger.jsonl", "coverage.jsonl"}
    approved_trace_record = (allow_trace_records and source.parent.name == ".uncamp"
                             and source.name in trace_record_names)
    approved_trace_tmp = is_trace_tmp(source, workspace)
    installed_metadata = (allow_installed_metadata and source.parent.name == ".uncamp"
                          and source.name in {"skills_source.txt", "install-manifest.json", "runtime"})
    installed_artifact = relative_path in (allow_installed_artifacts or [])
    if is_trace_state(source) and not (
        installed_metadata or installed_artifact or approved_trace_record or approved_trace_tmp
    ):
        raise TrashError(f"trace-state: {relative_path}")
    if is_never_delete(
        source,
        never_touch=never_touch,
        allow_trace_record=approved_trace_record,
        trace_tmp_project_root=workspace,
    ) and not (installed_metadata or installed_artifact):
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
    dest_root = trash_root or (workspace / "uncamp-out" / "trash")
    dest = dest_root / relative_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise TrashError(f"trash destination exists: {relative_path}")
    shutil.move(str(source), str(dest))
    return dest
