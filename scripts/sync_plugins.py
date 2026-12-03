#!/usr/bin/env python3
"""Regenerate the checked-in Trace host bundles and repository mirrors."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "scripts"))

from install_project import hook_files
from sync_rules import sync as sync_rule_sources
from trace_runtime.install_manifest import SKILLS, bundle_files

PACKAGE_MANIFEST = json.loads((ROOT / "plugins/trace/trace-install.json").read_text(encoding="utf-8"))
PLUGIN_SOURCE = ROOT / Path(PACKAGE_MANIFEST["components"]["hooks"]).parent
PLUGIN_ROOT = Path(PACKAGE_MANIFEST["generated_root"])
HOST_PACKAGES = PACKAGE_MANIFEST["host_packages"]
AGENT_PLUGIN = Path(".agents/plugins/trace")
AGENT_SKILLS = Path(".agents/skills")
BUNDLES = tuple(PLUGIN_ROOT / profile["output"] for profile in HOST_PACKAGES.values())
HOOK_SOURCE = ROOT / PACKAGE_MANIFEST["components"]["hooks"]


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
    hooks = {path.name: Artifact.read(path) for path in hook_files(HOOK_SOURCE)}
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
            elif definition == "$HOOKS":
                for hook_name, artifact in hooks.items():
                    target = output / relative.replace("{hook_file}", hook_name)
                    artifacts[target] = artifact
            elif isinstance(definition, dict) and "inline" in definition:
                artifacts[output / relative] = Artifact.json(_versioned(definition["inline"], version))
            else:
                artifacts[output / relative] = Artifact.read(PLUGIN_SOURCE / definition)
    artifacts[PLUGIN_ROOT / "trace-install.json"] = Artifact.read(ROOT / "plugins/trace/trace-install.json")
    return artifacts


def repository_artifacts(bundles: dict[Path, Artifact]) -> dict[Path, Artifact]:
    artifacts = {
        AGENT_PLUGIN / "hooks.json": bundles[bundle_path("antigravity", "hooks.json")],
        AGENT_PLUGIN / "plugin.json": bundles[bundle_path("antigravity", "plugin.json")],
    }
    for name in hook_files(HOOK_SOURCE):
        path = Path("hooks") / name.name
        artifacts[AGENT_PLUGIN / path] = bundles[bundle_path("antigravity", path.as_posix())]
    rules = PLUGIN_SOURCE / "hosts/rules-src"
    artifacts[AGENT_PLUGIN / "rules/AGENTS.md"] = Artifact.read(rules / "agents-plugin.md")
    artifacts[Path(".cursor/hooks.json")] = Artifact(
        bundles[bundle_path("cursor", "hooks/hooks.json")].content.replace(b"python3 hooks/", b"python3 plugins/trace/hooks/")
    )
    artifacts[Path(".codex/hooks.json")] = Artifact(
        bundles[bundle_path("codex", "hooks/hooks.json")].content.replace(b"${PLUGIN_ROOT}/hooks/", b"plugins/trace/hooks/")
    )
    for name, path in bundle_files(ROOT, SKILLS, include_cli_shim=False):
        artifact = Artifact.read(path)
        artifacts[AGENT_SKILLS / name] = artifact
        artifacts[AGENT_PLUGIN / "skills" / name] = artifact
    return artifacts


def extra_hook_scripts(directory: Path, artifacts: dict[Path, Artifact]) -> set[Path]:
    return {
        path.relative_to(ROOT) for path in (ROOT / directory).glob("*.py")
        if path.relative_to(ROOT) not in artifacts
    }


def extra_repository_files(artifacts: dict[Path, Artifact]) -> set[Path]:
    extras = extra_hook_scripts(AGENT_PLUGIN / "hooks", artifacts)
    for root in (AGENT_SKILLS, AGENT_PLUGIN / "skills"):
        # Walk the generated mirrors directly so files excluded from the new
        # bundle manifest (including the retired CLI and helper scripts) are
        # still detected and removed. Enumerating with bundle_files here would
        # hide precisely the stale generated files that need cleanup.
        for name in ("trace_runtime", *SKILLS):
            subtree = ROOT / root / name
            if not subtree.is_dir():
                continue
            for path in subtree.rglob("*"):
                if not path.is_file():
                    continue
                rel = path.relative_to(ROOT)
                # Generated skill payloads only. Leave host-local files alone.
                if rel not in artifacts and (path.suffix in {".py", ".md"}
                                             or path.name.endswith(".schema.json")
                                             or path.name == "tracectl"):
                    extras.add(rel)
        obsolete = ROOT / root / "trace-shared"
        if obsolete.is_dir():
            extras.update(path.relative_to(ROOT) for path in obsolete.rglob("*") if path.is_file())
    return extras


def write_changes(root: Path, artifacts: dict[Path, Artifact], extras: set[Path]) -> None:
    for rel, artifact in sorted(artifacts.items()):
        if not artifact.matches(root / rel):
            artifact.write(root / rel)
    for rel in sorted(extras):
        (root / rel).unlink(missing_ok=True)


def write_patch(destination: Path, artifacts: dict[Path, Artifact], extras: set[Path]) -> None:
    """Diff just the protected generated paths using an isolated Git index."""
    artifacts = {rel: artifact for rel, artifact in artifacts.items()
                 if rel.parts[0] in {".agents", ".codex"}}
    with tempfile.TemporaryDirectory(prefix="trace-plugin-patch-") as directory:
        scratch = Path(directory)
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args: str) -> bytes:
            return subprocess.run(
                ["git", "-c", "core.autocrlf=false", "-c", "core.filemode=true", *args],
                cwd=scratch, env=env, check=True, stdout=subprocess.PIPE,
            ).stdout

        git("init", "--quiet", "--template=")
        for rel in sorted(artifacts.keys() | extras):
            source = ROOT / rel
            if source.is_file() or source.is_symlink():
                path = scratch / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, path, follow_symlinks=False)
        git("add", "--force", "--all")
        before = git("write-tree").decode().strip()
        write_changes(scratch, artifacts, extras)
        git("add", "--force", "--all")
        destination.write_bytes(git(
            "diff", "--cached", "--binary", "--no-ext-diff", "--no-textconv",
            "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", before, "--",
        ))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="list generated files that differ from source")
    mode.add_argument("--bundles-only", action="store_true", help="refresh only the installable host bundles")
    mode.add_argument("--unprotected-only", action="store_true", help="refresh bundles and repository mirrors outside .agents/ and .codex/")
    mode.add_argument("--out-patch", type=Path, help="write a git patch for the protected .agents/ and .codex/ mirrors")
    args = parser.parse_args()
    # Keep generated host rule inputs fresh before packaging them. --check is
    # intentionally read-only for source files; CI checks them with sync_rules.
    if not args.check and not args.out_patch:
        sync_rule_sources()
    artifacts = bundle_artifacts()
    extras = set().union(*(extra_hook_scripts(bundle / "hooks", artifacts) for bundle in BUNDLES))
    if args.bundles_only:
        write_changes(ROOT, artifacts, extras)
        return 0
    mirrors = repository_artifacts(artifacts)
    mirror_extras = extra_repository_files(mirrors)
    if args.unprotected_only:
        mirrors = {rel: artifact for rel, artifact in mirrors.items() if rel.parts[0] not in {".agents", ".codex"}}
        mirror_extras = {rel for rel in mirror_extras if rel.parts[0] not in {".agents", ".codex"}}
        artifacts.update(mirrors)
        extras.update(mirror_extras)
        write_changes(ROOT, artifacts, extras)
        return 0
    if args.out_patch:
        write_patch(args.out_patch, mirrors, mirror_extras)
        return 0

    if args.check:
        # Assemble ignored install packages from canonical source, then check
        # only the checked-in repository mirrors for drift.
        write_changes(ROOT, artifacts, extras)
        drift = {rel for rel, artifact in mirrors.items() if not artifact.matches(ROOT / rel)}
        for path in sorted(drift | mirror_extras):
            reason = "obsolete" if path in mirror_extras else "missing or out of date"
            print(f"{path}: {reason}", file=sys.stderr)
        return int(bool(drift or mirror_extras))

    artifacts.update(mirrors)
    extras.update(mirror_extras)
    write_changes(ROOT, artifacts, extras)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
