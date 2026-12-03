#!/usr/bin/env python3
"""Install and remove project instructions and runtime artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import shutil
import os
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))
from trace_runtime.legacy_hooks import project_hook_configs, remove_legacy_hooks

START = "<!-- trace-rule:start v=2.0 -->"
END = "<!-- trace-rule:end -->"
RULE = (ROOT / "agent-rules" / "project-rule.md").read_text(encoding="utf-8").strip()

BLOCK = f"{START}\n{RULE}\n{END}\n"

def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _upsert(text: str) -> str:
    marker = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->.*?<!-- trace-rule:end -->", re.S)
    if marker.search(text):
        return marker.sub(lambda _: BLOCK, text, count=1)
    if "trace-memory-writer" in text or "trace-hygienic-setup" in text:
        return text.rstrip() + "\n\n" + BLOCK
    body = text.rstrip()
    if not body:
        return BLOCK
    return body + "\n\n" + BLOCK


def _strip(text: str) -> str:
    marker = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->.*?<!-- trace-rule:end -->", re.S)
    return marker.sub("", text, count=1)


def _cursor_rule(path: Path) -> None:
    front = (
        "---\n"
        "description: When to use Trace skills, even if the user did not name Trace.\n"
        "alwaysApply: true\n"
        "---\n\n"
    )
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    if not current.strip():
        current = front + BLOCK + "\n"
    elif re.search(r"<!-- trace-rule:start(?: v=[^>]*)? -->", current):
        current = _upsert(current)
    else:
        current = current.rstrip() + "\n\n" + BLOCK + "\n"
    _atomic_write(path, current)


def install_rules(project: Path, agents: set[str] | None = None) -> list[str]:
    project.mkdir(parents=True, exist_ok=True)
    written = []
    has_agents_filter = agents is not None and len(agents) > 0 and "all" not in agents

    if not has_agents_filter or "codex" in agents or "antigravity" in agents:
        agents_file = project / "AGENTS.override.md"
        if not agents_file.is_file():
            agents_file = project / "AGENTS.md"
        current = agents_file.read_text(encoding="utf-8") if agents_file.is_file() else ""
        _atomic_write(agents_file, _upsert(current))
        written.append(str(agents_file))

    if not has_agents_filter or "claude" in agents:
        claude = project / "CLAUDE.md"
        current = claude.read_text(encoding="utf-8") if claude.is_file() else ""
        _atomic_write(claude, _upsert(current))
        written.append(str(claude))

    if not has_agents_filter or "cursor" in agents or "windsurf" in agents or "copilot" in agents:
        rule = project / ".cursor" / "rules" / "trace.mdc"
        _cursor_rule(rule)
        written.append(str(rule))

    return written


def install_local_rules(project: Path, agents: set[str] | None = None) -> list[str]:
    """Untracked rule surfaces for --mode local. Never writes AGENTS.md/CLAUDE.md."""
    project.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    has_agents_filter = agents is not None and len(agents) > 0 and "all" not in agents

    if not has_agents_filter or "claude" in agents:
        claude_local = project / "CLAUDE.local.md"
        current = claude_local.read_text(encoding="utf-8") if claude_local.is_file() else ""
        _atomic_write(claude_local, _upsert(current))
        written.append(str(claude_local))
        claude_rule = project / ".claude" / "rules" / "trace.md"
        _atomic_write(claude_rule, BLOCK)
        written.append(str(claude_rule))

    if not has_agents_filter or "cursor" in agents or "windsurf" in agents or "copilot" in agents:
        rule = project / ".cursor" / "rules" / "trace.mdc"
        _cursor_rule(rule)
        written.append(str(rule))

    if not has_agents_filter or "codex" in agents or "antigravity" in agents:
        agents_local = project / "AGENTS.local.md"
        current = agents_local.read_text(encoding="utf-8") if agents_local.is_file() else ""
        _atomic_write(agents_local, _upsert(current))
        written.append(str(agents_local))

    return written


def remove_rules(project: Path) -> None:
    for rel in ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md", "AGENTS.local.md"):
        path = project / rel
        if not path.is_file():
            continue
        stripped = _strip(path.read_text(encoding="utf-8"))
        _atomic_write(path, stripped)
    for rule in (
        project / ".cursor" / "rules" / "trace.mdc",
        project / ".claude" / "rules" / "trace.md",
    ):
        if rule.is_file() and re.search(r"<!-- trace-rule:start(?: v=[^>]*)? -->", rule.read_text(encoding="utf-8")):
            stripped = _strip(rule.read_text(encoding="utf-8"))
            _atomic_write(rule, stripped)


def opted_out(project: Path) -> bool:
    return (project / ".trace" / "opt-out").is_file()


_LOCAL_EXCLUDE = (
    ".trace/",
    "CLAUDE.local.md",
    "AGENTS.local.md",
    ".cursor/rules/trace.mdc",
    ".claude/rules/trace.md",
)


def ensure_exclude(project: Path) -> None:
    exclude = project / ".git" / "info" / "exclude"
    if not exclude.parent.is_dir():
        return
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text(encoding="utf-8").splitlines() if exclude.is_file() else []
    missing = [line for line in _LOCAL_EXCLUDE if line not in existing]
    if not missing:
        return
    with exclude.open("a" if exclude.is_file() else "w", encoding="utf-8") as handle:
        if exclude.is_file() and existing and existing[-1] != "":
            handle.write("\n")
        for line in missing:
            handle.write(line + "\n")


def _project_install_ownership(project: Path) -> tuple[list[str], list[str]]:
    """Snapshot installer-owned output surfaces before the first write."""
    manifest = json.loads((ROOT / "plugins" / "trace" / "trace-install.json").read_text(encoding="utf-8"))
    data = manifest["components"]["project_install"]
    paths = [Path(value) for value in data["owned_paths"]]
    dirs = {Path(value) for value in data["owned_dirs"]}
    previous = project / ".trace" / "skills" / "trace_runtime" / "INSTALL-MANIFEST.json"
    prior_paths: list[str] = []
    prior_dirs: list[str] = []
    try:
        old = json.loads(previous.read_text(encoding="utf-8"))
        prior_paths = old.get("created_paths", [])
        prior_dirs = old.get("created_dirs", [])
    except (OSError, ValueError, TypeError):
        pass
    for path in paths:
        dirs.update(path.parents)
    created_paths = set(prior_paths) | {path.as_posix() for path in paths if not (project / path).exists() and not (project / path).is_symlink()}
    created_dirs = set(prior_dirs) | {path.as_posix() for path in dirs if path != Path(".") and not (project / path).exists()}
    return sorted(created_paths), sorted(created_dirs)


def install_project_cli(project: Path, source: Path, agents: set[str] | None, mode: str) -> None:
    from trace_runtime.install_manifest import LEGACY_SKILLS, SKILLS, bundle_files, obsolete_helper_copies

    skills = project / ".trace" / "skills"
    for legacy in LEGACY_SKILLS:
        if (skills / legacy).exists():
            _trash_owned(project, f".trace/skills/{legacy}")
    for obsolete, unchanged in obsolete_helper_copies(skills / "trace_runtime", source / "cli" / "trace_runtime",
                                                       preserve_cli_shim=True):
        if unchanged:
            _trash_owned(project, obsolete.relative_to(project).as_posix())
        else:
            print(f"left user-modified obsolete helper in place: {obsolete}", file=sys.stderr)
    for relative, source_file in bundle_files(source, SKILLS):
        destination = skills / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, destination)
    shim = project / ".trace" / "bin" / "tracectl"
    shim.parent.mkdir(parents=True, exist_ok=True)
    if not shim.is_symlink():
        shim.symlink_to("../skills/trace_runtime/scripts/tracectl")
    (project / ".trace" / "tmp").mkdir(exist_ok=True)


def write_project_manifest(project: Path, source: Path, agents: set[str] | None, mode: str,
                           created_paths: list[str], created_dirs: list[str]) -> None:
    from trace_runtime.install_manifest import SKILLS, write_manifest

    skills = project / ".trace" / "skills"
    reinstall = ["python3", str(source / "scripts" / "install_project.py"), "--project", str(project), "--mode", mode]
    if agents:
        reinstall += ["--agents", ",".join(sorted(agents))]
    created_paths = [relative for relative in created_paths if (project / relative).exists()]
    created_dirs = [relative for relative in created_dirs if (project / relative).is_dir()]
    write_manifest(source, skills, SKILLS, reinstall,
                   created_paths=created_paths, created_dirs=created_dirs)


def wire(
    project: Path,
    agents: set[str] | None = None,
    *,
    mode: str = "standard",
    ownership: tuple[list[str], list[str]] | None = None,
) -> str:
    project = project.expanduser().resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if opted_out(project):
        return f"opt-out present at {project}/.trace/opt-out; left instructions off"
    if mode not in {"local", "standard"}:
        raise ValueError(f"mode must be local|standard, got {mode!r}")
    created_paths, created_dirs = ownership or _project_install_ownership(project)
    # Standard: tracked AGENTS.md / CLAUDE.md / .cursor/rules.
    # Local: untracked CLAUDE.local.md / AGENTS.local.md / .claude/rules / .cursor/rules + exclude.
    if mode == "standard":
        install_rules(project, agents)
    else:
        install_local_rules(project, agents)
    for path in project_hook_configs(project):
        remove_legacy_hooks(path)
    install_project_cli(project, ROOT, agents, mode)
    ensure_exclude(project)
    write_project_manifest(project, ROOT, agents, mode, created_paths, created_dirs)
    # Default preferences (clean up with consent). Migrates legacy mode file.
    from trace_runtime.preferences import load_preferences, preferences_path, write_preferences  # noqa: E402

    prefs_file = preferences_path(project)
    if not prefs_file.is_file():
        load_preferences(project, migrate=True)
        if not prefs_file.is_file():
            write_preferences(project, mode="default", suppressed_items=[])
    agent_msg = f" for {', '.join(sorted(agents))}" if agents and "all" not in agents else ""
    return f"wired {mode} instructions in {project}{agent_msg}"


def _trash_owned(project: Path, relative: str) -> None:
    from trace_runtime.trash import fingerprint, move_to_trash
    import time

    source = project / relative
    if not source.exists() and not source.is_symlink():
        return
    expected = fingerprint(source)
    fixture_trash = os.environ.get("TRACE_INSTALL_TRASH_ROOT")
    if fixture_trash:
        mode, trash_root = "eval", Path(fixture_trash)
    elif os.sys.platform == "darwin":
        mode, trash_root = "macos", None
    else:
        mode = "eval"
        trash_root = Path(os.environ.get("TMPDIR", "/tmp")) / "trace-uninstall-trash" / hashlib.sha256(str(project).encode()).hexdigest()[:12] / str(time.time_ns())
    move_to_trash(project, relative, consent=[relative], expected_fingerprint=expected,
                  enforce_project_mode=False, enforce_git_guards=False,
                  allow_installed_metadata=True, allow_installed_artifacts=[relative],
                  mode=mode, trash_root=trash_root)


def _remove_owned_install(project: Path, manifest: dict | None, unchanged_created: set[str]) -> None:
    created = set((manifest or {}).get("created_paths", []))
    created_dirs = set((manifest or {}).get("created_dirs", []))

    # Remove only byte-identical runtime copies recorded by the install manifest.
    expected_files = (manifest or {}).get("files", {})
    for relative, digest in sorted(expected_files.items(), reverse=True):
        path = project / ".trace" / "skills" / relative
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            _trash_owned(project, path.relative_to(project).as_posix())

    # An older manifest can establish ownership of retired project adapters.
    for relative in sorted(unchanged_created):
        if relative in {".trace/hooks/enqueue.py", ".trace/hooks/cue_context.py",
                        ".trace/hooks/resolve_shared.py"}:
            _trash_owned(project, relative)

    shim = project / ".trace" / "bin" / "tracectl"
    if shim.is_symlink() and shim.readlink().as_posix() == "../skills/trace_runtime/scripts/tracectl":
        _trash_owned(project, shim.relative_to(project).as_posix())
    manifest_path = project / ".trace" / "skills" / "trace_runtime" / "INSTALL-MANIFEST.json"
    if manifest_path.is_file():
        _trash_owned(project, manifest_path.relative_to(project).as_posix())

    for top in (project / ".trace" / "skills", project / ".trace" / "bin"):
        if top.is_dir():
            for generated in top.rglob("*.pyc"):
                _trash_owned(project, generated.relative_to(project).as_posix())
            for directory, subdirs, _ in os.walk(top, topdown=False):
                try:
                    Path(directory).rmdir()
                except OSError:
                    pass

    for relative in sorted(created & unchanged_created):
        path = project / relative
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if relative.endswith((".md", ".mdc")):
            text = _strip(text)
            # Cursor's Trace-only rule file retains its installer frontmatter.
            if relative.endswith(".mdc") and text.startswith("---"):
                parts = text.split("---", 2)
                if len(parts) == 3 and "alwaysApply: true" in parts[1]:
                    text = parts[2]
        if not text.strip() or text.strip() == "{}":
            _trash_owned(project, relative)

    for relative in sorted(created_dirs, key=lambda value: len(Path(value).parts), reverse=True):
        directory = project / relative
        if directory.is_dir():
            try:
                directory.rmdir()
            except OSError:
                pass


def unwire(project: Path) -> str:
    manifest_path = project / ".trace" / "skills" / "trace_runtime" / "INSTALL-MANIFEST.json"
    try:
        install_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        install_manifest = None
    expected_created = (install_manifest or {}).get("created_content", {})
    unchanged_created = {relative for relative, digest in expected_created.items()
                         if (project / relative).is_file()
                         and hashlib.sha256((project / relative).read_bytes()).hexdigest() == digest}
    remove_rules(project)
    for path in project_hook_configs(project):
        remove_legacy_hooks(path)
    _remove_owned_install(project, install_manifest, unchanged_created)
    return f"removed Trace rules from {project}"


def opt_out(project: Path) -> str:
    unwire(project)
    marker = project / ".trace" / "opt-out"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("opt-out\n", encoding="utf-8")
    return f"opted out {project}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install or remove the Trace project rule")
    parser.add_argument("--project", required=True)
    parser.add_argument("--agents", help="Comma-separated coding agents (e.g. cursor,claude)")
    parser.add_argument("--host", help="Agent host (e.g. cursor, codex, claude, all)")
    parser.add_argument(
        "--mode",
        choices=("local", "standard"),
        default="standard",
        help="local: exclude+untracked local rules; standard: tracked AGENTS.md/CLAUDE.md/rules",
    )
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--opt-out", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--created-paths-json")
    parser.add_argument("--created-dirs-json")
    args = parser.parse_args(argv)
    project = Path(args.project).expanduser()

    agents_arg = args.agents or args.host
    selected_agents: set[str] | None = None
    if agents_arg:
        selected_agents = {a.strip().lower() for a in agents_arg.split(",") if a.strip()}

    if args.dry_run:
        action = "opt-out" if args.opt_out else "uninstall" if args.uninstall else f"wire:{args.mode}"
        print(f"would {action} {project}")
        return 0
    if args.opt_out:
        print(opt_out(project))
    elif args.uninstall:
        print(unwire(project))
    else:
        ownership = None
        if args.created_paths_json or args.created_dirs_json:
            ownership = (json.loads(args.created_paths_json or "[]"), json.loads(args.created_dirs_json or "[]"))
        print(wire(project, selected_agents, mode=args.mode, ownership=ownership))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
