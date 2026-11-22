#!/usr/bin/env python3
"""Installer boundary for an explicitly authorized exact package replacement/removal."""
import sys
import time
from pathlib import Path
from shared.safety import fingerprint
from shared.trash import move_to_trash

path = Path(sys.argv[1]).expanduser().absolute()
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
    }
    if sys.platform == "darwin":
        kwargs["mode"] = "macos"
    else:
        kwargs["mode"] = "eval"
        kwargs["trash_root"] = path.parent / ".trace-package-trash" / str(time.time_ns())
    destination = move_to_trash(path.parent, path.name, **kwargs)
    print(f"Moved previous package aside: {path} → {destination}")
