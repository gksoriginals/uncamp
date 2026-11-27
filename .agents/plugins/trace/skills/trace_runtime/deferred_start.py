"""Hold a parent SessionStart process baseline until Trace knows the project."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

from .core import atomic_write_text, exclusive_lock
from .preferences import host_enabled
from .project_root import default_index_path, load_index, skills_may_act, trace_project_root

MAX_AGE = timedelta(days=1)


def _path(identifier):
    key = sha256(identifier.encode("utf-8")).hexdigest()
    return default_index_path().parent / "deferred-starts" / f"{key}.json"


def _read(path):
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row["captured_at"])
        if timedelta(0) <= age < MAX_AGE:
            return row
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def eligible_roots(parent, host=None):
    index = default_index_path()
    roots = set()
    for item in load_index(index)["projects"]:
        if item.get("opt_out"):
            continue
        for entry in item.get("roots", []):
            child = Path(entry).expanduser().resolve()
            if (parent in child.parents and child.is_dir() and skills_may_act(child, index_path=index)
                    and (host is None or host_enabled(child, host))):
                roots.add(str(trace_project_root(child)))
    return sorted(roots)


def capture(parent, roots, identifier, host, captured_at, rows, anchor):
    if not rows:
        return False
    path = _path(identifier)
    with exclusive_lock(path.parent / "store"):
        for stale in path.parent.glob("*.json"):
            if _read(stale) is None:
                stale.unlink(missing_ok=True)
        if _read(path) is None:
            atomic_write_text(path, json.dumps({
                "captured_at": captured_at, "host": host, "parent": str(parent),
                "roots": roots, "anchor": anchor,
                "processes": [{"pid": row.pid, "started_at": row.started_at} for row in rows],
            }))
    return True


def can_attach(root, identifier):
    row = _read(_path(identifier))
    return bool(row and str(root) in row["roots"] and row.get("project") in (None, str(root)))


def has_unclaimed(root, identifier, host):
    """True only for an eligible deferred start that has not attached to a project yet."""
    row = _read(_path(identifier))
    return bool(row and host in ("unknown", row.get("host"))
                and str(root) in row["roots"] and not row.get("project"))


def claim(root, identifier, host):
    path = _path(identifier)
    if not path.is_file():
        return None
    with exclusive_lock(path.parent / "store"):
        row = _read(path)
        if (row is None or host not in ("unknown", row["host"])
                or str(root) not in row["roots"] or row.get("project") not in (None, str(root))):
            return None
        if not row.get("project"):
            row["project"] = str(root)
            atomic_write_text(path, json.dumps(row))
        return row


def route(parent, identifier, host, *, ending=False):
    path = _path(identifier)
    if not path.is_file():
        return None
    with exclusive_lock(path.parent / "store"):
        row = _read(path)
        if row is None or row["parent"] != str(parent) or row["host"] != host:
            return None
        if ending and not row.get("project"):
            path.unlink(missing_ok=True)
        return Path(row["project"]) if row.get("project") else None


def discard(root, identifier, host):
    path = _path(identifier)
    if path.is_file():
        with exclusive_lock(path.parent / "store"):
            row = _read(path)
            if row and row.get("project") == str(root) and row["host"] == host:
                path.unlink(missing_ok=True)
