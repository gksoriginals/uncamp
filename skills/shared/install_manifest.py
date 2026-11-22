"""Content manifest for an installed Trace skills bundle and its CLI."""
from __future__ import annotations

import hashlib
import json
import shlex
from pathlib import Path

from .io import atomic_write_text

NAME = "INSTALL-MANIFEST.json"
SKILLS = ("hygienic-setup", "session-end-cleanup", "memory-writer", "trace")


def inventory(root: Path, names, *, shared: str) -> dict[str, str]:
    result = {}
    for name in ("trace-shared", *names):
        subtree = root / (shared if name == "trace-shared" else name)
        for path in sorted(subtree.rglob("*")):
            relative = path.relative_to(subtree)
            if (any(part in {"tests", "__pycache__"} or part.startswith(".") for part in relative.parts)
                    or path.name == NAME or path.suffix == ".pyc" or not path.is_file()):
                continue
            result[f"{name}/{relative.as_posix()}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def write_manifest(source: Path, installed: Path, names, reinstall: list[str]) -> None:
    manifest = {"source": str(source.resolve()), "skills": list(names),
                "version": (source / "shared" / "VERSION").read_text().strip(),
                "files": inventory(source, names, shared="shared"), "reinstall": shlex.join(reinstall)}
    atomic_write_text(installed / "trace-shared" / NAME, json.dumps(manifest, indent=2) + "\n")


def check_manifest(shared: Path, cli: Path, *, launcher: Path | None = None) -> dict:
    try:
        manifest = json.loads((shared / NAME).read_text(encoding="utf-8"))
        names = manifest["skills"]
        expected = manifest["files"]
        source = Path(manifest["source"])
        installed = inventory(shared.parent, names, shared=shared.name)
        source_exists = (source / "shared" / "VERSION").is_file()
        current = inventory(source, names, shared="shared") if source_exists else expected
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
