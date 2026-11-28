#!/usr/bin/env python3
"""Stage the first-run installer payload inside Trace.app resources."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def stage(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for relative in (
        "cli/trace_runtime", "cli/tracectl", "skills", "agent-rules",
        "scripts/install_project.py", "scripts/sync_plugins.py", "scripts/sync_rules.py", "scripts/trash_existing.py",
        "scripts/__init__.py", "plugins/trace/trace-install.json", "plugins/trace/hooks",
        "plugins/trace/hosts",
    ):
        source = ROOT / relative
        target = destination / relative
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", "tests", ".DS_Store"))
        elif source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    cli = destination / "cli/tracectl"
    cli.chmod(0o755)
    (destination / "build/plugins").mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(destination / "scripts/sync_plugins.py"), "--bundles-only"],
                   cwd=destination, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: stage_app_installer.py DESTINATION")
    stage(Path(sys.argv[1]).resolve())
