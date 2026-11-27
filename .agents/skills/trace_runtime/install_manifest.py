"""Content manifest for an installed Trace skills bundle and its CLI."""
from __future__ import annotations

import hashlib
import json
import shlex
from collections.abc import Iterator
from pathlib import Path

from .core import atomic_write_text

NAME = "INSTALL-MANIFEST.json"
SKILLS = ("trace-hygienic-setup", "trace-session-end", "trace-memory-writer", "trace")
# Folder names before skill folders matched their `name:` fields; old installs are moved to Trash.
LEGACY_SKILLS = {"hygienic-setup": "trace-hygienic-setup", "session-end-cleanup": "trace-session-end",
                 "memory-writer": "trace-memory-writer"}
OBSOLETE_AGENT_HELPER_SCRIPTS = (
    "brief.py", "consent_check.py", "coverage_report.py", "drain_hooks.py", "formats.py",
    "full_pass.py", "items.py", "kind_upsert.py", "note_workload.py", "project_root.py",
    "record.py", "rescue_paths.py", "session_end.py", "session_start.py", "session_status.py",
    "session_usage.py", "setup_change_cue.py", "space_account.py", "tracectl", "trash_check.py",
    "trash_path.py", "trash_risks.py", "trash_worktree.py",
)


def obsolete_helper_copies(installed_runtime: Path, source_runtime: Path, *,
                           preserve_cli_shim: bool = False) -> Iterator[tuple[Path, bool]]:
    """Yield obsolete agent helper/CLI copies and whether they match source."""
    import hashlib

    names = [name for name in OBSOLETE_AGENT_HELPER_SCRIPTS
             if not (preserve_cli_shim and name == "tracectl")]
    for name in names:
        installed = installed_runtime / "scripts" / name
        source = source_runtime / "scripts" / name
        if installed.is_file() and not installed.is_symlink():
            matches = source.is_file() and hashlib.sha256(installed.read_bytes()).digest() == hashlib.sha256(source.read_bytes()).digest()
            yield installed, matches


def bundle_files(root: Path, names, *, shared: str = "cli/trace_runtime",
                 skills_root: str | None = "skills", include_cli_shim: bool = True) -> Iterator[tuple[str, Path]]:
    for name in ("trace_runtime", *names):
        if name == "trace_runtime":
            subtree = root / shared
        else:
            subtree = root / skills_root / name if skills_root else root / name
        for path in sorted(subtree.rglob("*")):
            relative = path.relative_to(subtree)
            if (any(part in {"tests", "__pycache__"} or part.startswith(".") for part in relative.parts)
                    or path.name == NAME or path.suffix == ".pyc" or not path.is_file()):
                continue
            # Legacy helper CLIs were replaced by MCP tools. Do not ship them
            # beside skills where an agent could continue invoking the old
            # shell protocol. Keep only the installer/app CLI and its loader.
            if (name == "trace_runtime" and relative.parts[:1] == ("scripts",)
                    and relative.name not in {"_runtime_path.py", "tracectl"}):
                continue
            if name == "trace_runtime" and relative.name == "tracectl" and not include_cli_shim:
                continue
            if name != "trace_runtime" or skills_root is None:
                yield f"{name}/{relative.as_posix()}", path
            else:
                yield f"trace_runtime/{relative.as_posix()}", path
    package_manifest = root / "plugins/trace/trace-install.json"
    if package_manifest.is_file():
        yield "trace_runtime/trace-install.json", package_manifest
    rule_root = root / "agent-rules"
    if not rule_root.is_dir():
        rule_root = root / shared / "agent-rules"
    for path in sorted(rule_root.rglob("*")) if rule_root.is_dir() else ():
        relative = path.relative_to(rule_root)
        if (any(part in {"__pycache__"} or part.startswith(".") for part in relative.parts)
                or path.suffix == ".pyc" or not path.is_file()):
            continue
        yield f"trace_runtime/agent-rules/{relative.as_posix()}", path


def inventory(root: Path, names, *, shared: str = "cli/trace_runtime",
              skills_root: str | None = "skills") -> dict[str, str]:
    return {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in bundle_files(root, names, shared=shared, skills_root=skills_root)
    }


def write_manifest(source: Path, installed: Path, names, reinstall: list[str], *,
                   created_paths: list[str] | None = None,
                   created_dirs: list[str] | None = None) -> None:
    owned_paths = sorted(set(created_paths or []))
    manifest = {"source": str(source.resolve()), "skills": list(names),
                "version": (source / "cli/trace_runtime" / "VERSION").read_text().strip(),
                "files": inventory(source, names), "reinstall": shlex.join(reinstall),
                "created_paths": owned_paths,
                "created_content": {relative: hashlib.sha256((installed.parent.parent / relative).read_bytes()).hexdigest()
                                    for relative in owned_paths
                                    if (installed.parent.parent / relative).is_file()},
                "created_dirs": sorted(set(created_dirs or []))}
    atomic_write_text(installed / "trace_runtime" / NAME, json.dumps(manifest, indent=2) + "\n")


def check_manifest(shared: Path, cli: Path, *, launcher: Path | None = None) -> dict:
    try:
        manifest = json.loads((shared / NAME).read_text(encoding="utf-8"))
        names = manifest["skills"]
        expected = manifest["files"]
        source = Path(manifest["source"])
        installed = inventory(shared.parent, names, shared=shared.name, skills_root=None)
        source_exists = (source / "cli/trace_runtime" / "VERSION").is_file()
        current = inventory(source, names) if source_exists else expected
        cli_hash = hashlib.sha256(cli.read_bytes()).hexdigest() if cli.is_file() else None
        reasons = []
        if expected != installed:
            reasons.append("installed skill content differs from its manifest")
        if current != expected:
            reasons.append("source skills or CLI changed")
        if cli_hash != current.get("trace_runtime/scripts/tracectl"):
            reasons.append("installed CLI differs from the source CLI")
        if launcher is not None and (not launcher.is_file() or not launcher.samefile(cli)):
            reasons.append("project shim does not point to the installed CLI")
        return {"status": "stale" if reasons else "current", "version": manifest["version"],
                "reasons": reasons, "reinstall": manifest["reinstall"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "stale", "reasons": ["install manifest missing or invalid"]}
