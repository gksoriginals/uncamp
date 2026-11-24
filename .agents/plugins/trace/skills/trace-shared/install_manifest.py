"""Content manifest for an installed Trace skills bundle and its CLI."""
from __future__ import annotations

import hashlib
import json
import shlex
import tempfile
from collections.abc import Iterator
from pathlib import Path

from .core import atomic_write_text

NAME = "INSTALL-MANIFEST.json"
SKILLS = ("hygienic-setup", "session-end-cleanup", "memory-writer", "trace")


def bundle_files(root: Path, names, *, shared: str = "runtime/shared",
                 skills_root: str | None = "skills") -> Iterator[tuple[str, Path]]:
    for name in ("trace-shared", *names):
        if name == "trace-shared":
            subtree = root / shared
        else:
            subtree = root / skills_root / name if skills_root else root / name
        for path in sorted(subtree.rglob("*")):
            relative = path.relative_to(subtree)
            if (any(part in {"tests", "__pycache__"} or part.startswith(".") for part in relative.parts)
                    or path.name == NAME or path.suffix == ".pyc" or not path.is_file()):
                continue
            yield f"{name}/{relative.as_posix()}", path
    rule_root = root / "agent-rules"
    if not rule_root.is_dir():
        rule_root = root / shared / "agent-rules"
    for path in sorted(rule_root.rglob("*")) if rule_root.is_dir() else ():
        relative = path.relative_to(rule_root)
        if (any(part in {"__pycache__"} or part.startswith(".") for part in relative.parts)
                or path.suffix == ".pyc" or not path.is_file()):
            continue
        yield f"trace-shared/agent-rules/{relative.as_posix()}", path


def inventory(root: Path, names, *, shared: str = "runtime/shared",
              skills_root: str | None = "skills") -> dict[str, str]:
    return {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in bundle_files(root, names, shared=shared, skills_root=skills_root)
    }


def retire_project_modules(source: Path, installed: Path) -> None:
    """Preserve obsolete modules from the previous install outside its import path."""
    try:
        previous = json.loads((installed / NAME).read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    if not isinstance(previous, dict):
        return
    retired = [
        path for path in installed.glob("*.py")
        if f"trace-shared/{path.name}" in previous
        and path.is_file() and not path.is_symlink() and not (source / path.name).is_file()
    ]
    if retired:
        # Trace state stays within .trace. This is a package migration that
        # preserves the old files, including any local changes to them.
        archive = Path(tempfile.mkdtemp(prefix=".retired-", dir=installed))
        for path in sorted(retired):
            try:
                path.rename(archive / path.name)
            except FileNotFoundError:
                # Another reinstall may already have moved the same file.
                continue


def write_manifest(source: Path, installed: Path, names, reinstall: list[str]) -> None:
    manifest = {"source": str(source.resolve()), "skills": list(names),
                "version": (source / "runtime/shared" / "VERSION").read_text().strip(),
                "files": inventory(source, names), "reinstall": shlex.join(reinstall)}
    atomic_write_text(installed / "trace-shared" / NAME, json.dumps(manifest, indent=2) + "\n")


def check_manifest(shared: Path, cli: Path, *, launcher: Path | None = None) -> dict:
    try:
        manifest = json.loads((shared / NAME).read_text(encoding="utf-8"))
        names = manifest["skills"]
        expected = manifest["files"]
        source = Path(manifest["source"])
        installed = inventory(shared.parent, names, shared=shared.name, skills_root=None)
        source_exists = (source / "runtime/shared" / "VERSION").is_file()
        current = inventory(source, names) if source_exists else expected
        cli_hash = hashlib.sha256(cli.read_bytes()).hexdigest() if cli.is_file() else None
        reasons = []
        if expected != installed:
            reasons.append("installed skill content differs from its manifest")
        if current != expected:
            reasons.append("source skills or CLI changed")
        if cli_hash != current.get("trace-shared/scripts/tracectl"):
            reasons.append("installed CLI differs from the source CLI")
        if launcher is not None and (not launcher.is_file() or not launcher.samefile(cli)):
            reasons.append("project shim does not point to the installed CLI")
        return {"status": "stale" if reasons else "current", "version": manifest["version"],
                "reasons": reasons, "reinstall": manifest["reinstall"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "stale", "reasons": ["install manifest missing or invalid"]}
