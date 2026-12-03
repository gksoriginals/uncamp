"""One shared Trace runtime per machine: the Python package plus its own venv.

Every host's MCP server and lifecycle hooks run ``~/.trace/runtime/venv/bin/python``
with ``~/.trace/runtime`` on ``PYTHONPATH``. Installing it once replaces per-host
copies of the package and ``uv run --with`` resolution on every MCP start.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PYTHON_VERSION = "3.12"


def runtime_dir(home: Path) -> Path:
    return home / ".trace" / "runtime"


def runtime_python(home: Path) -> Path:
    return runtime_dir(home) / "venv" / "bin" / "python"


def _uv() -> str:
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("Trace requires uv to build its runtime; install uv first")
    return str(Path(uv).resolve())


def install_runtime(home: Path, source_package: Path, *, dry_run: bool = False) -> list[str]:
    """Copy the runtime package and make sure its venv has the pinned requirements."""
    target = runtime_dir(home)
    python = runtime_python(home)
    if dry_run:
        return [f"would install Trace runtime -> {target}"]
    actions = []
    # Same file set the host skill bundles ship: the package without legacy helper
    # scripts, plus the canonical project rule and package manifest it reads at runtime.
    from .install_manifest import bundle_files
    for relative, path in bundle_files(source_package.parents[1], [], include_cli_shim=False):
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
    # Record the installer source so project setup finds scripts/install_project.py
    # without depending on ~/.trace/skills_source.txt.
    from .install_manifest import write_manifest
    source_root = source_package.parents[1]
    write_manifest(source_root, target, [], [sys.executable, str(source_root / "cli/trace_runtime/scripts/tracectl"), "init"])
    actions.append(f"installed Trace runtime package -> {target / 'trace_runtime'}")

    requirements = source_package / "mcp-requirements.txt"
    marker = target / "venv" / ".requirements"
    wanted = requirements.read_text(encoding="utf-8")
    current = marker.read_text(encoding="utf-8") if marker.is_file() else None
    if python.is_file() and current == wanted:
        actions.append(f"Trace runtime venv already current: {python}")
        return actions
    env = {**os.environ, "UV_CACHE_DIR": str(home / "Library/Caches/Trace/uv"),
           # Skip probing broken system Pythons; use a uv-managed interpreter.
           "UV_PYTHON_PREFERENCE": "only-managed"}
    uv = _uv()
    if not python.is_file():
        subprocess.run([uv, "venv", "--quiet", "--python", PYTHON_VERSION, str(target / "venv")],
                       check=True, env=env)
    subprocess.run([uv, "pip", "install", "--quiet", "--python", str(python), "-r", str(requirements)],
                   check=True, env=env)
    marker.write_text(wanted, encoding="utf-8")
    actions.append(f"built Trace runtime venv -> {python}")
    return actions
