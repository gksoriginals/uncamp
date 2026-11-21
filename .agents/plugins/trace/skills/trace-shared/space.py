"""Honest space accounting: moved-to-Trash ≠ free-space change (PRD / ADR-0053)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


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
