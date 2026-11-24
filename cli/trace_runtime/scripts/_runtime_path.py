"""Add the private CLI package root for source and installed helper scripts."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_ROOT = Path(__file__).resolve().parents[1]


def ensure_trace_runtime() -> Path:
    if (SCRIPT_ROOT.parent / "__init__.py").is_file():
        package_root = SCRIPT_ROOT.parent
    elif (SCRIPT_ROOT / "trace_runtime" / "__init__.py").is_file():
        package_root = SCRIPT_ROOT / "trace_runtime"
    else:
        package_root = SCRIPT_ROOT
    import_root = package_root.parent
    if str(import_root) not in sys.path:
        sys.path.insert(0, str(import_root))
    return package_root
