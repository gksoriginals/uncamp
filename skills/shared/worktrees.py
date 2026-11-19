"""Git-aware linked worktree assessment and gated removal (ADR-0009)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from .project_mode import allows_cleanup
from .safety import fingerprint, is_never_delete
from .trash import TrashError, move_to_trash

Outcome = Literal["protected", "keep", "decide_later", "propose"]
DecideReason = Literal[
    "merge-unknown",
    "worktree-dirty",
    "worktree-in-use",
    "worktree-unique-ignored",
]

REGENERABLE_IGNORED = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        "target",
        "dist",
        "build",
        ".next",
        "__pycache__",
        ".pytest_cache",
        ".turbo",
        ".parcel-cache",
    }
)


@dataclass
class WorktreeInfo:
    path: str
    head: str | None = None
    branch: str | None = None
    bare: bool = False
    detached: bool = False
    locked: bool = False
    prunable: bool = False
    primary: bool = False


@dataclass
class AssessResult:
    path: str
    outcome: Outcome
    reason: str | None = None
    decide_later: DecideReason | None = None
    branch: str | None = None
    head: str | None = None
    merge_proof: str | None = None
    fetch_at: str | None = None
    primary_path: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None and v != {}}


def _git(root: Path, args: list[str], *, check: bool = False, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=check,
        timeout=timeout,
    )


def _git_ok(root: Path, args: list[str], **kwargs: Any) -> bool:
    return _git(root, args, **kwargs).returncode == 0


def _git_out(root: Path, args: list[str], **kwargs: Any) -> str:
    proc = _git(root, args, **kwargs)
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def list_worktrees(repo_root: Path | str) -> list[WorktreeInfo]:
    root = Path(repo_root).expanduser().resolve()
    proc = _git(root, ["worktree", "list", "--porcelain"])
    if proc.returncode != 0:
        return []
    trees: list[WorktreeInfo] = []
    current: dict[str, Any] = {}
    for line in (proc.stdout or "").splitlines():
        if not line.strip():
            if current.get("path"):
                trees.append(_info_from_block(current, primary=not trees))
            current = {}
            continue
        if line.startswith("worktree "):
            if current.get("path"):
                trees.append(_info_from_block(current, primary=not trees))
            current = {"path": line[len("worktree ") :]}
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD ") :]
        elif line.startswith("branch "):
            ref = line[len("branch ") :]
            current["branch"] = ref.removeprefix("refs/heads/")
        elif line == "bare":
            current["bare"] = True
        elif line == "detached":
            current["detached"] = True
        elif line.startswith("locked"):
            current["locked"] = True
        elif line.startswith("prunable"):
            current["prunable"] = True
    if current.get("path"):
        trees.append(_info_from_block(current, primary=not trees))
    return trees


def _info_from_block(block: dict[str, Any], *, primary: bool) -> WorktreeInfo:
    return WorktreeInfo(
        path=str(Path(block["path"]).resolve()),
        head=block.get("head"),
        branch=block.get("branch"),
        bare=bool(block.get("bare")),
        detached=bool(block.get("detached")),
        locked=bool(block.get("locked")),
        prunable=bool(block.get("prunable")),
        primary=primary,
    )


def default_branch(repo_root: Path) -> str | None:
    for candidate in (
        ["symbolic-ref", "refs/remotes/origin/HEAD"],
        ["rev-parse", "--abbrev-ref", "origin/HEAD"],
    ):
        out = _git_out(repo_root, candidate)
        if out:
            return out.removeprefix("refs/remotes/origin/").removeprefix("origin/")
    for name in ("main", "master"):
        if _git_ok(repo_root, ["show-ref", "--verify", "--quiet", f"refs/remotes/origin/{name}"]):
            return name
    return None


def _fetch_origin_default(repo_root: Path) -> tuple[bool, str | None, str | None]:
    """Returns (ok, default_branch, fetch_at_iso)."""
    branch = default_branch(repo_root)
    fetch_at = datetime.now(timezone.utc).isoformat()
    if not _git_ok(repo_root, ["remote", "get-url", "origin"]):
        return False, branch, fetch_at
    # Fetch the remote default tip; failure means merge-unknown, not unmerged.
    args = ["fetch", "--quiet", "origin"]
    if branch:
        args.append(f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    ok = _git_ok(repo_root, args, timeout=180)
    if ok and branch is None:
        branch = default_branch(repo_root)
    return ok, branch, fetch_at


def _is_merged(repo_root: Path, head: str, remote_default: str) -> tuple[bool, str | None]:
    tip = f"origin/{remote_default}"
    if not _git_ok(repo_root, ["rev-parse", "--verify", tip]):
        return False, None
    if _git_ok(repo_root, ["merge-base", "--is-ancestor", head, tip]):
        return True, f"ancestor:{tip}"
    # Squash/rebase fallback via cherry (empty output lines mean equivalent).
    cherry = _git_out(repo_root, ["cherry", tip, head])
    lines = [ln for ln in cherry.splitlines() if ln.strip()]
    if lines and all(ln.startswith("=") for ln in lines):
        return True, f"cherry-equivalent:{tip}"
    # No unique commits (+) means fully equivalent set.
    if lines and not any(ln.startswith("+") for ln in lines):
        return True, f"cherry-no-unique:{tip}"
    return False, None


def _is_clean(worktree_path: Path) -> bool:
    proc = _git(worktree_path, ["status", "--porcelain"])
    return proc.returncode == 0 and not (proc.stdout or "").strip()


def _process_in_use(worktree_path: Path) -> Literal["yes", "no", "unknown"]:
    target = str(worktree_path.resolve())
    try:
        # lsof cwd: paths under the worktree.
        lsof = subprocess.run(
            ["lsof", "-a", "-d", "cwd", "-Fn"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return "unknown"
    if lsof.returncode not in (0, 1):
        return "unknown"
    for line in (lsof.stdout or "").splitlines():
        if not line.startswith("n"):
            continue
        cwd = line[1:]
        if cwd == target or cwd.startswith(target + os.sep):
            return "yes"
    # ps argv / cwd fallback via macOS ps.
    try:
        ps = subprocess.run(
            ["ps", "-ax", "-o", "pid=,command="],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return "no"
    if ps.returncode != 0:
        return "unknown"
    for line in (ps.stdout or "").splitlines():
        if target in line:
            return "yes"
    return "no"


def _ignored_files(worktree_path: Path) -> list[Path]:
    proc = _git(worktree_path, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"])
    if proc.returncode != 0 or not proc.stdout:
        return []
    rels = [p for p in proc.stdout.split("\0") if p]
    return [worktree_path / rel for rel in rels]


def _unique_ignored(
    worktree_path: Path, primary_path: Path
) -> tuple[bool, list[str]]:
    """True when an ignored file is a secret or not regenerable/identical to primary."""
    problems: list[str] = []
    for path in _ignored_files(worktree_path):
        if not path.exists():
            continue
        if is_never_delete(path):
            problems.append(str(path))
            continue
        name = path.name
        top = path.relative_to(worktree_path).parts[0] if path != worktree_path else name
        if top in REGENERABLE_IGNORED or name in REGENERABLE_IGNORED:
            continue
        # Compare to primary counterpart when present.
        try:
            rel = path.relative_to(worktree_path)
        except ValueError:
            problems.append(str(path))
            continue
        counterpart = primary_path / rel
        if counterpart.is_file() and path.is_file():
            if fingerprint(path) == fingerprint(counterpart):
                continue
            problems.append(str(path))
            continue
        if not counterpart.exists() and path.is_file():
            # Unique ignored content — protect.
            problems.append(str(path))
    return bool(problems), problems


def assess_worktree(
    repo_root: Path | str,
    worktree_path: Path | str,
    *,
    fetch: bool = True,
) -> AssessResult:
    root = Path(repo_root).expanduser().resolve()
    target = Path(worktree_path).expanduser().resolve()
    trees = list_worktrees(root)
    primary = next((t for t in trees if t.primary), None)
    match = next((t for t in trees if Path(t.path).resolve() == target), None)
    if match is None:
        return AssessResult(
            path=str(target),
            outcome="keep",
            reason="not-a-linked-worktree",
            primary_path=primary.path if primary else None,
        )
    if match.primary or match.bare:
        return AssessResult(
            path=str(target),
            outcome="protected",
            reason="primary-or-bare",
            branch=match.branch,
            head=match.head,
            primary_path=primary.path if primary else str(target),
        )
    if match.locked:
        return AssessResult(
            path=str(target),
            outcome="protected",
            reason="locked",
            branch=match.branch,
            head=match.head,
            primary_path=primary.path if primary else None,
        )

    fetch_ok, remote_default, fetch_at = (True, default_branch(root), None)
    if fetch:
        fetch_ok, remote_default, fetch_at = _fetch_origin_default(root)
    if not fetch_ok or not remote_default or not match.head:
        return AssessResult(
            path=str(target),
            outcome="decide_later",
            decide_later="merge-unknown",
            reason="fetch-or-default-failed" if not fetch_ok else "missing-head-or-default",
            branch=match.branch,
            head=match.head,
            fetch_at=fetch_at,
            primary_path=primary.path if primary else None,
        )

    merged, proof = _is_merged(root, match.head, remote_default)
    if not merged:
        return AssessResult(
            path=str(target),
            outcome="keep",
            reason="not-merged-to-origin-default",
            branch=match.branch,
            head=match.head,
            fetch_at=fetch_at,
            primary_path=primary.path if primary else None,
            details={"remote_default": remote_default},
        )

    if not _is_clean(target):
        return AssessResult(
            path=str(target),
            outcome="decide_later",
            decide_later="worktree-dirty",
            reason="dirty-worktree",
            branch=match.branch,
            head=match.head,
            merge_proof=proof,
            fetch_at=fetch_at,
            primary_path=primary.path if primary else None,
        )

    in_use = _process_in_use(target)
    if in_use != "no":
        return AssessResult(
            path=str(target),
            outcome="decide_later",
            decide_later="worktree-in-use",
            reason="in-use" if in_use == "yes" else "in-use-unknown",
            branch=match.branch,
            head=match.head,
            merge_proof=proof,
            fetch_at=fetch_at,
            primary_path=primary.path if primary else None,
        )

    primary_path = Path(primary.path) if primary else root
    unique, problems = _unique_ignored(target, primary_path)
    if unique:
        return AssessResult(
            path=str(target),
            outcome="decide_later",
            decide_later="worktree-unique-ignored",
            reason="unique-ignored-files",
            branch=match.branch,
            head=match.head,
            merge_proof=proof,
            fetch_at=fetch_at,
            primary_path=str(primary_path),
            details={"paths": problems[:20]},
        )

    return AssessResult(
        path=str(target),
        outcome="propose",
        reason="merged-clean-idle",
        branch=match.branch,
        head=match.head,
        merge_proof=proof,
        fetch_at=fetch_at,
        primary_path=str(primary_path),
    )


def assess_all(repo_root: Path | str, *, fetch: bool = True) -> list[AssessResult]:
    root = Path(repo_root).expanduser().resolve()
    trees = list_worktrees(root)
    # Fetch once for the batch.
    if fetch and trees:
        _fetch_origin_default(root)
    return [assess_worktree(root, t.path, fetch=False) for t in trees if not t.primary]


def admin_dir_for(repo_root: Path, worktree_path: Path) -> Path | None:
    """Locate .git/worktrees/<name> for a linked worktree."""
    gitfile = worktree_path / ".git"
    if gitfile.is_file():
        text = gitfile.read_text(encoding="utf-8").strip()
        if text.startswith("gitdir:"):
            gitdir = Path(text.split(":", 1)[1].strip())
            if not gitdir.is_absolute():
                gitdir = (worktree_path / gitdir).resolve()
            else:
                gitdir = gitdir.resolve()
            return gitdir if gitdir.is_dir() else None
    # Fallback: match by path under common admin dir.
    admin_root = repo_root / ".git" / "worktrees"
    if not admin_root.is_dir():
        return None
    for child in admin_root.iterdir():
        gitdir_file = child / "gitdir"
        if not gitdir_file.is_file():
            continue
        pointed = Path(gitdir_file.read_text(encoding="utf-8").strip())
        if pointed.resolve() == (worktree_path / ".git").resolve() or pointed.resolve() == worktree_path.resolve():
            return child
    return None


@dataclass
class RemoveResult:
    ok: bool
    outcome: str
    reason: str | None = None
    trash_destination: str | None = None
    journal_path: str | None = None
    assess: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


def remove_worktree(
    repo_root: Path | str,
    worktree_path: Path | str,
    *,
    consent: bool,
    trash_root: Path | None = None,
    mode: str = "eval",
) -> RemoveResult:
    """Trash a linked worktree after recheck; journal admin dir; prune. Never git worktree remove."""
    root = Path(repo_root).expanduser().resolve()
    target = Path(worktree_path).expanduser().resolve()

    if not allows_cleanup(root):
        return RemoveResult(ok=False, outcome="skipped", reason="discovery-only")
    if not consent:
        return RemoveResult(ok=False, outcome="skipped", reason="no-consent")

    assess = assess_worktree(root, target, fetch=True)
    if assess.outcome != "propose":
        return RemoveResult(
            ok=False,
            outcome="skipped",
            reason=f"recheck:{assess.outcome}:{assess.decide_later or assess.reason}",
            assess=assess.to_dict(),
        )

    admin = admin_dir_for(root, target)
    if admin is None or not admin.is_dir():
        return RemoveResult(
            ok=False,
            outcome="failed",
            reason="admin-dir-missing",
            assess=assess.to_dict(),
        )

    journal_root = root / ".trace" / "worktree-journal"
    journal_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    entry_dir = journal_root / f"{target.name}-{stamp}"
    entry_dir.mkdir(parents=True, exist_ok=False)
    admin_copy = entry_dir / "admin"
    shutil.copytree(admin, admin_copy)
    meta = {
        "path": str(target),
        "branch": assess.branch,
        "head": assess.head,
        "merge_proof": assess.merge_proof,
        "fetch_at": assess.fetch_at,
        "admin_source": str(admin),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (entry_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    # Move worktree directory to Trash (workspace or macos). Parent of target + name.
    try:
        dest = move_to_trash(
            target.parent,
            target.name,
            consent=[target.name],
            expected_fingerprint=fingerprint(target),
            trash_root=trash_root,
            mode=mode,  # type: ignore[arg-type]
        )
    except TrashError as exc:
        shutil.rmtree(entry_dir, ignore_errors=True)
        return RemoveResult(
            ok=False,
            outcome="failed",
            reason=str(exc),
            journal_path=str(entry_dir),
            assess=assess.to_dict(),
        )

    prune = _git(root, ["worktree", "prune"])
    if prune.returncode != 0:
        return RemoveResult(
            ok=False,
            outcome="failed",
            reason=f"trashed-but-prune-failed:{(prune.stderr or prune.stdout or '').strip()}",
            trash_destination=str(dest),
            journal_path=str(entry_dir),
            assess=assess.to_dict(),
        )

    (entry_dir / "outcome.json").write_text(
        json.dumps(
            {
                "outcome": "moved",
                "trash_destination": str(dest),
                "pruned": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return RemoveResult(
        ok=True,
        outcome="moved",
        trash_destination=str(dest),
        journal_path=str(entry_dir),
        assess=assess.to_dict(),
    )


def is_linked_worktree_path(repo_root: Path | str, path: Path | str) -> bool:
    root = Path(repo_root).expanduser().resolve()
    target = Path(path).expanduser().resolve()
    for tree in list_worktrees(root):
        if tree.primary:
            continue
        tree_path = Path(tree.path).resolve()
        if target == tree_path or target.is_relative_to(tree_path):
            return True
    return False
