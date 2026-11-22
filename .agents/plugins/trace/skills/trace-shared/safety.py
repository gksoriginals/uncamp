"""Conservative path guards shared by skills and the action boundary."""

from __future__ import annotations

import hashlib
from pathlib import Path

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

    These hold durable preferences and memory — never cleanup candidates.
    Does not treat the global index home `~/.trace` specially beyond path shape:
    any `.../.trace/...` segment is state, including project-local `.trace/`.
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


def is_never_delete(path: Path | str, never_touch: list[str] | None = None) -> bool:
    if is_trace_state(path):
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
