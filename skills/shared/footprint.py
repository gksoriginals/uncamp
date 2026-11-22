"""Session footprint outside the project tree: shared caches and /tmp scratch.

Point readings only. A directory we cannot measure stays a lower bound so the
UI can show ≥ rather than a false zero.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

SCRATCH_MARKERS = ("prettier-", "page-dump", "pagedump", "page_dump")


def default_cache_dirs(home: Path | None = None) -> list[Path]:
    root = Path(home or Path.home())
    return [
        root / ".npm",
        root / ".cache",
        root / ".yarn" / "cache",
        root / "Library" / "Caches" / "pnpm",
    ]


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
    if not path.exists():
        return 0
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


def _scratch_name(name: str) -> bool:
    text = name.lower()
    return any(marker in text for marker in SCRATCH_MARKERS)


def snapshot_scratch(tmp_dirs: list[Path] | None = None) -> dict[str, int]:
    """Map scratch path → size for session-shaped files under the tmp roots."""
    sizes: dict[str, int] = {}
    for root in tmp_dirs if tmp_dirs is not None else default_tmp_dirs():
        if not root.is_dir():
            continue
        try:
            children = list(root.iterdir())
        except OSError:
            continue
        for child in children:
            if not _scratch_name(child.name):
                continue
            measured = measure_tree(child, timeout=1.0)
            if measured is None:
                try:
                    measured = child.stat().st_size
                except OSError:
                    continue
            sizes[str(child)] = measured
    return sizes


def diff_footprint(
    before_caches: dict[str, int | None],
    after_caches: dict[str, int | None],
    before_scratch: dict[str, int],
    after_scratch: dict[str, int],
) -> dict[str, Any]:
    parts: list[dict[str, Any]] = []
    total = 0
    lower = False
    names = set(before_caches) | set(after_caches)
    for name in sorted(names):
        start = before_caches.get(name)
        end = after_caches.get(name)
        if start is None or end is None:
            lower = True
            parts.append({"name": name, "bytes": None, "lower_bound": True})
            continue
        delta = max(0, end - start)
        total += delta
        if delta:
            parts.append({"name": name, "bytes": delta, "lower_bound": False})
    for path, size in after_scratch.items():
        previous = before_scratch.get(path, 0)
        delta = max(0, size - previous)
        if path not in before_scratch or delta:
            total += delta if path in before_scratch else size
            parts.append({"name": path, "bytes": delta if path in before_scratch else size, "lower_bound": False})
    return {"bytes": total, "lower_bound": lower, "parts": parts}


def read_caches(paths: list[Path]) -> dict[str, int | None]:
    return {str(path): measure_tree(path) for path in paths}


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
