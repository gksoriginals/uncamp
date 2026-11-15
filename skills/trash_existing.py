#!/usr/bin/env python3
"""Installer boundary for an explicitly authorized exact package replacement/removal."""
import sys
from pathlib import Path
from shared.safety import fingerprint
from shared.trash import move_to_trash

path = Path(sys.argv[1]).expanduser().absolute()
if path.exists():
    # Installer callers supply exact owned package paths, never a glob or a parent tree.
    expected = fingerprint(path)
    destination = move_to_trash(path.parent, path.name, consent=[path.name],
                                expected_fingerprint=expected, mode="macos")
    print(f"Moved previous package to Trash: {path} → {destination}")
