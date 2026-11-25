"""Trash, fingerprint, rescue and linked-worktree safety boundaries and receipts."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .preferences import refuse_trash_if_record_only, refuse_trash_if_suppressed
from .project_root import primary_worktree_path, trace_project_root


# Conservative path guards shared by skills and the action boundary.

# Directional never-delete prefixes. Must stay aligned with app TrashService /
# trash_check.py (ADR-0051). Product expands this with user never-touch list.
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

# Trace's own bundle is replaceable during an explicitly requested app update.
# The exception is for this exact bundle root only; other Applications entries
# and anything inside the bundle remain protected.
REPLACEABLE_APP_BUNDLE = "/Applications/Trace.app"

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
    """True for Trace project state (`.trace/`) and the app's Application Support store.

    This is a broad Trace-owned-state classification used by discovery too.
    Trash has a narrow, separate exception for exact descendants of project
    `.trace/tmp/`; durable records remain protected. Does not treat the global
    index home `~/.trace` specially beyond path shape.
    """
    raw = str(Path(path).expanduser())
    resolved = str(Path(path).expanduser().resolve()) if Path(path).expanduser().exists() else raw
    for candidate in (raw, resolved):
        parts = Path(candidate).parts
        if ".trace" in parts:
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
    tmp_root = _resolved(Path(root) / ".trace" / "tmp")
    target = _resolved(path)
    expected_tmp_root = str(Path(root) / ".trace" / "tmp")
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
        if prefix == "/Applications" and resolved == REPLACEABLE_APP_BUNDLE:
            continue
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


# Directory fingerprints sample children so a deep edit changes identity (ADR-0053).
# Caps keep confirm-time checks bounded; format must stay aligned with Fingerprint.swift.
_DIR_FP_MAX_ENTRIES = 4096
_DIR_FP_SKIP_NAMES = {".git", ".trace", "node_modules", ".venv", "venv", "__pycache__"}


def _dir_content_digest(root: Path) -> str:
    """Sample up to N entries for detail, but always fold whole-tree totals (ADR-0056).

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


# Shared Trash pre-checks used by skills and (via trash_check.py) the app.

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
    """Move one exact relative path to Trash under user approval or a researched decision.

    Research authority requires exact current fingerprint, non-empty evidence ids,
    and decision reasoning. It does not bypass any generic scope or safety check.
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
    if not user_authorized and not research_authorized:
        raise TrashError(f"not authorized for retirement: {relative_path}")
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
    approved_trace_record = (allow_trace_records and source.parent.name == ".trace"
                             and source.name in trace_record_names)
    approved_trace_tmp = is_trace_tmp(source, workspace)
    installed_metadata = (allow_installed_metadata and source.parent.name == ".trace"
                          and source.name in {"skills_source.txt", "install-manifest.json"})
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
    dest_root = trash_root or (workspace / "trace-out" / "trash")
    dest = dest_root / relative_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise TrashError(f"trash destination exists: {relative_path}")
    shutil.move(str(source), str(dest))
    return dest


# Rescue-before-remove: copy unique/valuable files aside before Trash (ADR-0053).

def rescue_dir(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "rescue"


def plan_rescue(
    project_root: Path | str,
    paths: list[Path | str],
) -> dict[str, Any]:
    """List what would be copied aside. Never moves or Trashes."""
    root = Path(project_root).expanduser().resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    items: list[dict[str, Any]] = []
    for raw in paths:
        src = Path(raw).expanduser()
        if not src.is_absolute():
            src = (root / src).resolve()
        else:
            try:
                src = src.resolve()
            except OSError:
                pass
        if is_trace_state(src):
            items.append({"path": str(src), "ok": False, "reason": "trace-state"})
            continue
        if not src.exists():
            items.append({"path": str(src), "ok": False, "reason": "missing"})
            continue
        try:
            rel = src.relative_to(root)
        except ValueError:
            items.append({"path": str(src), "ok": False, "reason": "outside-project"})
            continue
        dest = rescue_dir(root) / stamp / rel
        items.append(
            {
                "path": str(src),
                "ok": True,
                "fingerprint": fingerprint(src),
                "rescue_to": str(dest),
            }
        )
    return {
        "schema_version": 1,
        "kind": "rescue_plan",
        "project_root": str(root),
        "stamp": stamp,
        "items": items,
        "note": "Copy aside before Trash when files may be unique. Not macOS Trash restore.",
    }


def rescue_paths(
    project_root: Path | str,
    paths: list[Path | str],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    plan = plan_rescue(project_root, paths)
    if dry_run:
        return {**plan, "enacted": False}
    root = Path(plan["project_root"])
    rescued: list[dict[str, Any]] = []
    for item in plan["items"]:
        if not item.get("ok"):
            rescued.append(item)
            continue
        src = Path(item["path"])
        dest = Path(item["rescue_to"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            rescued.append({**item, "ok": False, "reason": "rescue-destination-exists"})
            continue
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
        rescued.append({**item, "rescued": True, "rescue_fingerprint": fingerprint(dest)})
    manifest = rescue_dir(root) / plan["stamp"] / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    body = {
        **plan,
        "enacted": True,
        "items": rescued,
        "manifest": str(manifest),
    }
    manifest.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return body


# Trash risk ledger — make “only copy is in the Trash” visible (ADR-0057).

LEDGER_NAME = "trash-ledger.jsonl"


def ledger_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / LEDGER_NAME


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def content_sha256(path: Path | str) -> str | None:
    """Content digest for uniqueness (inode-free so rescue copies still match)."""
    p = Path(path)
    if not p.is_file():
        return None
    digest = hashlib.sha256()
    try:
        with p.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def rescue_has_content(project_root: Path | str, content_digest: str) -> bool:
    """True when `.trace/rescue/` still holds a file with this content digest."""
    root = rescue_dir(project_root)
    if not content_digest or not root.is_dir():
        return False
    try:
        for child in root.rglob("*"):
            if not child.is_file():
                continue
            if content_sha256(child) == content_digest:
                return True
    except OSError:
        return False
    return False


def record_trash_move(
    project_root: Path | str,
    *,
    source_path: str,
    trash_destination: str,
    fingerprint_before: str,
    bytes_moved: int | None = None,
    only_copy: bool | None = None,
    content_digest: str | None = None,
    session_id: str | None = None,
    authorization_basis: str | None = None,
    evidence_ids: list[str] | None = None,
    decision_reasoning: str | None = None,
) -> dict[str, Any]:
    """Append a Trash move. only_copy defaults to True when no rescue content matches."""
    root = Path(project_root).expanduser().resolve()
    digest = content_digest
    if digest is None:
        digest = content_sha256(source_path)
    rescued = bool(digest and rescue_has_content(root, digest))
    if only_copy is None:
        # Directories / unreadable: treat as only-copy unless explicitly cleared.
        only_copy = not rescued
    row = {
        "schema_version": 1,
        "kind": "trash_move",
        "recorded_at": _now(),
        "project": str(root),
        "source_path": source_path,
        "trash_destination": trash_destination,
        "fingerprint": fingerprint_before,
        "content_sha256": digest,
        "bytes_moved_to_trash": bytes_moved,
        "session_id": session_id,
        **({"authorization_basis": authorization_basis} if authorization_basis else {}),
        **({"evidence_ids": list(evidence_ids)} if evidence_ids else {}),
        **({"decision_reasoning": decision_reasoning} if decision_reasoning else {}),
        "rescued_copy_kept": rescued,
        "only_copy_in_trash": bool(only_copy),
        "note": (
            "Only copy is in the Trash — emptying Trash may destroy unique content."
            if only_copy
            else "A Trace rescue copy remains under .trace/rescue/ (or only_copy was cleared)."
        ),
    }
    path = ledger_path(root)
    _append(path, row)
    return row


def open_only_copy_risks(project_root: Path | str) -> dict[str, Any]:
    """List Trash moves still flagged as only-copy (newest first, capped)."""
    root = Path(project_root).expanduser().resolve()
    path = ledger_path(root)
    risks: list[dict[str, Any]] = []
    if path.is_file():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            if row.get("kind") != "trash_move":
                continue
            if not row.get("only_copy_in_trash"):
                continue
            # If a rescue copy appeared later, drop from open risk.
            digest = str(row.get("content_sha256") or "")
            if digest and rescue_has_content(root, digest):
                continue
            risks.append(
                {
                    "source_path": row.get("source_path"),
                    "trash_destination": row.get("trash_destination"),
                    "recorded_at": row.get("recorded_at"),
                    "bytes_moved_to_trash": row.get("bytes_moved_to_trash"),
                    "note": row.get("note"),
                }
            )
            if len(risks) >= 50:
                break
    return {
        "schema_version": 1,
        "kind": "trash_only_copy_risks",
        "project_root": str(root),
        "count": len(risks),
        "items": risks,
        "note": "Trace never empties macOS Trash; this list only makes unique-copy risk visible.",
    }


# Linked-worktree removal: safety checks, Trash, then git worktree prune.
#
# Never uses `git worktree remove` or permanent `rm` (ADR-0009 / ADR-0052 / ADR-0056).
# General move_to_trash still refuses linked worktrees; this helper is the enact path.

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


def _resolved_worktree(path: Path | str) -> Path:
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
    wt = _resolved_worktree(worktree_path)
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
