"""Session footprint outside the project tree: shared caches and /tmp scratch.

Point readings only. A directory we cannot measure stays a lower bound so the
UI can show ≥ rather than a false zero.

Cache roots are a measurement scope. On macOS that scope is the user cache
root ``~/Library/Caches`` when it exists, plus the XDG cache home
(``$XDG_CACHE_HOME`` or ``~/.cache``) when it exists. Those are where the
platform keeps caches. They are not a list of tools whose folders count.
The agent reports any other paths for this session as ``cache_paths``.

``/tmp`` scratch is every direct child created or modified on or after the
session start and owned by the current user. Names do not decide what counts.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any

from .session_contract import parse_stamp
from .thresholds import START_FOOTPRINT_BUDGET_SECONDS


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
) -> dict[str, int | None]:
    """Sizes of direct tmp children created or modified on or after session start.

    Without a parseable session start there is no provenance cutoff, so the
    reading is empty. Names are not a filter.
    """
    if parse_stamp(session_started_at) is None:
        return {}
    sizes: dict[str, int | None] = {}
    for child in _tmp_children(tmp_dirs):
        if not touched_on_or_after(child, session_started_at):
            continue
        sizes[str(child)] = _child_size(child, timeout=1.0)
    return sizes


def snapshot_tmp_baseline(
    tmp_dirs: list[Path] | None = None,
    *,
    budget_s: float = START_FOOTPRINT_BUDGET_SECONDS,
) -> dict[str, int | None]:
    """Size of each direct tmp child at session start.

    This is the baseline a later scratch reading diffs against. It does not
    choose which names count. Children still unread when the budget runs out
    stay unknown.
    """
    deadline = time.monotonic() + budget_s
    sizes: dict[str, int | None] = {}
    for child in _tmp_children(tmp_dirs):
        if _entry_epoch(child) is None:
            continue
        if time.monotonic() >= deadline:
            sizes[str(child)] = None
            continue
        remaining = max(0.1, deadline - time.monotonic())
        sizes[str(child)] = _child_size(child, timeout=min(1.0, remaining))
    return sizes


def diff_footprint(
    before_caches: dict[str, int | None],
    after_caches: dict[str, int | None],
    before_scratch: dict[str, int | None],
    after_scratch: dict[str, int | None],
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
        if size is None or (path in before_scratch and before_scratch.get(path) is None):
            lower = True
            parts.append({"name": path, "candidate": True, "bytes": None, "lower_bound": True})
            continue
        if path not in before_scratch:
            total += size
            parts.append({"name": path, "candidate": True, "bytes": size, "lower_bound": False})
            continue
        previous = int(before_scratch[path] or 0)
        delta = max(0, size - previous)
        if delta:
            total += delta
            parts.append({"name": path, "candidate": True, "bytes": delta, "lower_bound": False})
    return {"bytes": total, "lower_bound": lower, "parts": parts}


def read_caches(paths: list[Path], *, deadline: float | None = None) -> dict[str, int | None]:
    sizes = {}
    for path in paths:
        remaining = deadline - time.monotonic() if deadline is not None else 2.0
        sizes[str(path)] = measure_tree(path, timeout=min(2.0, remaining)) if remaining > 0 else None
    return sizes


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
