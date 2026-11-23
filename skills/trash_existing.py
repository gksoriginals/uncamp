#!/usr/bin/env python3
"""Installer boundary for an explicitly authorized exact package replacement/removal."""
import sys
from pathlib import Path
import time
from shared.trash import fingerprint, move_to_trash

path = Path(sys.argv[1]).expanduser().absolute()
installed_metadata = len(sys.argv) > 2 and sys.argv[2] == "--installed-metadata"
if installed_metadata and (path.parent.name != ".trace" or path.name not in {"skills_source.txt", "install-manifest.json"}):
    raise SystemExit("refusing non-installer metadata path")
if path.exists():
    # Installer callers supply exact owned package paths, never a glob or a parent tree.
    expected = fingerprint(path)
    # Host skill package replacement is not project cleanup — skip Discovery gate.
    # macOS uses Trash. Other hosts move the package aside; they do not delete it.
    kwargs = {
        "consent": [path.name],
        "expected_fingerprint": expected,
        "enforce_project_mode": False,
        "enforce_git_guards": False,
        "allow_installed_metadata": installed_metadata,
    }
    if sys.platform == "darwin":
        kwargs["mode"] = "macos"
    else:
        kwargs["mode"] = "eval"
        kwargs["trash_root"] = path.parent / ".trace-package-trash" / str(time.time_ns())
    destination = move_to_trash(path.parent, path.name, **kwargs)
    print(f"Moved previous package aside: {path} → {destination}")
