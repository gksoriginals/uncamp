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
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "scripts"))

from install_project import hook_files
from shared.install_manifest import SKILLS, bundle_files

PLUGIN_ROOT = Path("plugins")
MARKETPLACE = PLUGIN_ROOT / "marketplaces/trace"
AGENT_PLUGIN = Path(".agents/plugins/trace")
AGENT_SKILLS = Path(".agents/skills")
BUNDLE_HOSTS = ("antigravity", "claude", "codex", "cursor")
BUNDLES = tuple(PLUGIN_ROOT / host for host in BUNDLE_HOSTS) + (MARKETPLACE,)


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


def bundle_artifacts() -> dict[Path, Artifact]:
    artifacts = {}
    hooks = {path.name: Artifact.read(path) for path in hook_files(ROOT / "integrations" / "hooks")}
    configs = {host: Artifact.read(ROOT / PLUGIN_ROOT / "hooks-src" / f"{host}.json")
               for host in BUNDLE_HOSTS}
    for bundle in BUNDLES:
        for name, artifact in hooks.items():
            artifacts[bundle / "hooks" / name] = artifact
    for host, config in configs.items():
        suffix = "hooks.json" if host == "antigravity" else "hooks/hooks.json"
        artifacts[PLUGIN_ROOT / host / suffix] = config
    artifacts[MARKETPLACE / "hooks/hooks.json"] = configs["claude"]
    artifacts[MARKETPLACE / "hooks/codex.json"] = configs["codex"]

    version = (ROOT / "runtime/shared/VERSION").read_text(encoding="utf-8").strip()
    base = {
        "name": "trace",
        "description": "Trace skills and hooks for project-work session baselines and cleanup.",
        "version": version,
    }
    default_hooks = "./hooks/hooks.json"
    codex_hooks = "./hooks/codex.json"
    for path in (
        PLUGIN_ROOT / "antigravity/plugin.json",
        PLUGIN_ROOT / "claude/.claude-plugin/plugin.json",
        MARKETPLACE / ".claude-plugin/plugin.json",
    ):
        artifacts[path] = Artifact.json(base)
    artifacts[PLUGIN_ROOT / "codex/.codex-plugin/plugin.json"] = Artifact.json(
        dict(base, hooks=default_hooks)
    )
    artifacts[MARKETPLACE / ".codex-plugin/plugin.json"] = Artifact.json(dict(base, hooks=codex_hooks))
    artifacts[MARKETPLACE / "plugin.json"] = Artifact.json(
        dict(base, hooks=default_hooks, extensions={"com.openai": {"hooks": codex_hooks}})
    )
    artifacts[MARKETPLACE / ".claude-plugin/marketplace.json"] = Artifact.json({
        "name": "trace-local",
        "owner": {"name": "trace"},
        "metadata": {"description": "Trace storage hygiene: enqueue-only stop/session-end hooks."},
        "plugins": [{
            "name": "trace",
            "source": "./",
            "description": "Trace project hooks that only enqueue work for Full drain→enact.",
            "version": version,
            "category": "productivity",
        }],
    })
    artifacts[PLUGIN_ROOT / "cursor/.cursor-plugin/plugin.json"] = Artifact.json({
        "name": base["name"],
        "displayName": "Trace",
        "version": version,
        "description": base["description"],
        "rules": "./rules",
        "hooks": default_hooks,
    })
    rule_source = ROOT / PLUGIN_ROOT / "rules-src"
    artifacts[PLUGIN_ROOT / "cursor/rules/trace.mdc"] = Artifact.read(rule_source / "project-cursor.mdc")
    artifacts[PLUGIN_ROOT / "antigravity/rules/AGENTS.md"] = Artifact.read(rule_source / "agents-plugin.md")
    return artifacts


def repository_artifacts(bundles: dict[Path, Artifact]) -> dict[Path, Artifact]:
    artifacts = {
        AGENT_PLUGIN / "hooks.json": bundles[PLUGIN_ROOT / "antigravity/hooks.json"],
        AGENT_PLUGIN / "plugin.json": bundles[PLUGIN_ROOT / "antigravity/plugin.json"],
    }
    for name in hook_files(ROOT / "integrations" / "hooks"):
        path = Path("hooks") / name.name
        artifacts[AGENT_PLUGIN / path] = bundles[PLUGIN_ROOT / "antigravity" / path]
    rules = ROOT / PLUGIN_ROOT / "rules-src"
    artifacts[AGENT_PLUGIN / "rules/AGENTS.md"] = Artifact.read(rules / "agents-plugin.md")
    artifacts[Path(".cursor/rules/trace.mdc")] = Artifact.read(rules / "project-cursor.mdc")
    artifacts[Path(".cursor/hooks.json")] = Artifact(
        bundles[PLUGIN_ROOT / "cursor/hooks/hooks.json"].content.replace(b"python3 hooks/", b"python3 integrations/hooks/")
    )
    artifacts[Path(".codex/hooks.json")] = Artifact(
        bundles[PLUGIN_ROOT / "codex/hooks/hooks.json"].content.replace(b"${PLUGIN_ROOT}/hooks/", b"integrations/hooks/")
    )
    for name, path in bundle_files(ROOT, SKILLS):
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
        for name, path in bundle_files(ROOT / root, SKILLS, shared="trace-shared", skills_root=None):
            rel = root / name
            # Generated skill payloads only. Leave host-local files alone.
            if rel not in artifacts and (path.suffix in {".py", ".md"} or path.name.endswith(".schema.json")):
                extras.add(rel)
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

    artifacts.update(mirrors)
    extras.update(mirror_extras)
    if args.check:
        drift = {rel for rel, artifact in artifacts.items() if not artifact.matches(ROOT / rel)}
        for path in sorted(drift | extras):
            reason = "obsolete" if path in extras else "missing or out of date"
            print(f"{path}: {reason}", file=sys.stderr)
        return int(bool(drift or extras))

    write_changes(ROOT, artifacts, extras)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
