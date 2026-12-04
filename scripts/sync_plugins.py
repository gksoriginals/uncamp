#!/usr/bin/env python3
"""Generate the installable Trace host bundles."""

from __future__ import annotations

import argparse
import json
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "scripts"))

from sync_rules import sync as sync_rule_sources
from trace_runtime.install_manifest import SKILLS

PACKAGE_MANIFEST = json.loads((ROOT / "plugins/trace/trace-install.json").read_text(encoding="utf-8"))
PLUGIN_SOURCE = ROOT / "plugins/trace"
PLUGIN_ROOT = Path(PACKAGE_MANIFEST["generated_root"])
HOST_PACKAGES = PACKAGE_MANIFEST["host_packages"]
BUNDLES = tuple(PLUGIN_ROOT / profile["output"] for profile in HOST_PACKAGES.values())


def bundle_path(package: str, relative: str) -> Path:
    return PLUGIN_ROOT / HOST_PACKAGES[package]["output"] / relative


@dataclass(frozen=True)
class Artifact:
    content: bytes
    executable: bool = False

    @classmethod
    def read(cls, source: Path) -> Artifact:
        return cls(source.read_bytes(), bool(source.stat().st_mode & stat.S_IXUSR))

    @classmethod
    def json(cls, contents: dict) -> Artifact:
        return cls((json.dumps(contents, indent=2, ensure_ascii=False) + "\n").encode())

    def matches(self, path: Path) -> bool:
        return not path.is_symlink() and path.is_file() and self == self.read(path)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(self.content)
                handle.flush()
                temporary.chmod(0o755 if self.executable else 0o644)
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


def _versioned(value, version: str):
    if isinstance(value, str):
        return value.replace("${TRACE_VERSION}", version)
    if isinstance(value, list):
        return [_versioned(item, version) for item in value]
    if isinstance(value, dict):
        return {key: _versioned(item, version) for key, item in value.items()}
    return value


def bundle_artifacts() -> dict[Path, Artifact]:
    artifacts = {}
    version = (ROOT / PACKAGE_MANIFEST["version_source"]).read_text(encoding="utf-8").strip()
    for package_name, profile in HOST_PACKAGES.items():
        output = PLUGIN_ROOT / profile["output"]
        for relative, definition in profile["files"].items():
            if definition == "$SKILLS":
                for skill in SKILLS:
                    folder = ROOT / "skills" / skill
                    for path in sorted(folder.rglob("*")):
                        part = path.relative_to(folder)
                        if path.is_file() and "__pycache__" not in part.parts and path.suffix != ".pyc":
                            target = output / relative.replace("{skill_file}", f"{skill}/{part.as_posix()}")
                            artifacts[target] = Artifact.read(path)
            elif isinstance(definition, dict) and "inline" in definition:
                artifacts[output / relative] = Artifact.json(_versioned(definition["inline"], version))
            else:
                artifacts[output / relative] = Artifact.read(PLUGIN_SOURCE / definition)
    artifacts[PLUGIN_ROOT / "trace-install.json"] = Artifact.read(ROOT / "plugins/trace/trace-install.json")
    return artifacts


def obsolete_hook_files(root: Path) -> set[Path]:
    paths = [root / "hooks.json", root / "hooks"]
    paths.extend(path.relative_to(ROOT) for path in (ROOT / root / "hooks").rglob("*"))
    return {relative for relative in paths if (ROOT / relative).exists()}



def write_changes(root: Path, artifacts: dict[Path, Artifact], extras: set[Path]) -> None:
    for rel, artifact in sorted(artifacts.items()):
        if not artifact.matches(root / rel):
            artifact.write(root / rel)
    for rel in sorted(extras, key=lambda path: (len(path.parts), path), reverse=True):
        path = root / rel
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="list generated files that differ from source")
    mode.add_argument("--bundles-only", action="store_true", help="refresh only the installable host bundles")
    mode.add_argument("--unprotected-only", action="store_true", help="refresh installable host bundles")
    args = parser.parse_args()
    # Keep generated host rule inputs fresh before packaging them. --check is
    # intentionally read-only for source files; CI checks them with sync_rules.
    if not args.check:
        sync_rule_sources()
    artifacts = bundle_artifacts()
    extras = set().union(*(obsolete_hook_files(bundle) for bundle in BUNDLES))
    write_changes(ROOT, artifacts, extras)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
