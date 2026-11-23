"""Make this package importable as ``shared`` from source or installed hosts.

Source layout:  runtime/shared/scripts/*.py
Installed host: ~/.cursor/skills/trace-shared/scripts/*.py
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def ensure_shared() -> Path:
    if "shared" not in sys.modules:
        pkg = types.ModuleType("shared")
        pkg.__path__ = [str(PACKAGE_ROOT)]
        sys.modules["shared"] = pkg
    return PACKAGE_ROOT
