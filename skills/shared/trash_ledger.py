"""Trash risk ledger — make “only copy is in the Trash” visible (ADR-0057).

Trace never empties macOS Trash. This ledger records moves so the user (and app)
can see when the working tree no longer holds a rescued copy of unique content.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .rescue import rescue_dir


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
