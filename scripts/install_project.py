#!/usr/bin/env python3
"""Project rule line and stop/session-end hooks.

Idempotent and removable. Hooks point at the shared session lifecycle adapters.
A project with .trace/opt-out does not get the rule or the hooks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import shutil
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

START = "<!-- trace-rule:start v=2.0 -->"
END = "<!-- trace-rule:end -->"
RULE = (ROOT / "agent-rules" / "project-rule.md").read_text(encoding="utf-8").strip()

BLOCK = f"{START}\n{RULE}\n{END}\n"
ENQUEUE = ".trace/hooks/enqueue.py"
HOOK_MARK = ".trace/hooks/enqueue.py"
CODEX_TRUST_NOTE = (
    "Codex runs a project hook only after it is trusted. Approve the prompt, or record the hash "
    "Codex shows, in ~/.codex/config.toml. Trace does not write that file. Example:\n"
    '[hooks.state."<absolute-hook-path>:stop:0:0"]\n'
    'trusted_hash = "<hash Codex displays>"\n'
    "Re-running the installer repairs a project whose hook copy is missing resolve_shared.py."
)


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
    for rel in ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", "AGENTS.local.md"):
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


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _is_ours(command: str) -> bool:
    return (
        ".trace/hooks/" in command
        or "plugins/trace/hooks/" in command
        or HOOK_MARK in command
        or "trace-hook" in command
    )


def _cursor_hooks(data: dict, base_command: str, start_command: str) -> dict:
    data = dict(data)
    data["version"] = data.get("version") or 1
    hooks = dict(data.get("hooks") or {})
    # sessionEnd is the session-end trigger: headless cursor-agent never fires stop.
    for event, command in (
        ("sessionStart", f"{start_command} --host cursor"),
        ("sessionEnd", f"{base_command} --event sessionEnd --host cursor"),
        ("stop", f"{base_command} --event stop --host cursor"),
    ):
        kept = [item for item in (hooks.get(event) or []) if not _is_ours(str(item.get("command", "")))]
        kept.append({"command": command})
        hooks[event] = kept
    data["hooks"] = hooks
    return data


def _claude_or_codex_hooks(data: dict, base_command: str, start_command: str, *, host: str) -> dict:
    data = dict(data)
    hooks = dict(data.get("hooks") or {})
    for event, command in (
        ("SessionStart", f"{start_command} --host {host}"),
        ("Stop", f"{base_command} --event Stop --host {host}"),
        ("SessionEnd", f"{base_command} --event SessionEnd --host {host}"),
    ):
        groups = []
        for group in hooks.get(event) or []:
            inner = [item for item in (group.get("hooks") or []) if not _is_ours(str(item.get("command", "")))]
            if inner:
                group = dict(group)
                group["hooks"] = inner
                groups.append(group)
        groups.append(
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": command,
                        "timeout": 10 if event == "SessionStart" else 3,
                    }
                ]
            }
        )
        hooks[event] = groups
    data["hooks"] = hooks
    return data


def _claude_plugin_installed() -> bool:
    """True when Claude Code has the Trace plugin enabled, so its hooks already run."""
    if os.environ.get("TRACE_FORCE_PROJECT_HOOKS") == "1":
        return False
    try:
        settings = json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool((settings.get("enabledPlugins") or {}).get("trace@trace-local"))


def _git_tracked(project: Path, path: Path) -> bool:
    """Hook files hold this machine's absolute paths; never rewrite a committed one."""
    try:
        result = subprocess.run(
            ["git", "-C", str(project), "ls-files", "--error-unmatch", str(path.relative_to(project))],
            capture_output=True, text=True,
        )
    except (OSError, ValueError):
        return False
    return result.returncode == 0


def _strip_commands(data: dict) -> dict:
    data = dict(data)
    hooks = dict(data.get("hooks") or {})
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        if groups and isinstance(groups[0], dict) and "command" in groups[0] and "hooks" not in groups[0]:
            kept = [item for item in groups if not _is_ours(str(item.get("command", "")))]
        else:
            kept = []
            for group in groups:
                if not isinstance(group, dict):
                    kept.append(group)
                    continue
                inner = [item for item in (group.get("hooks") or []) if not _is_ours(str(item.get("command", "")))]
                if inner:
                    group = dict(group)
                    group["hooks"] = inner
                    kept.append(group)
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    data["hooks"] = hooks
    return data


def _remove_trace_hooks(path: Path) -> None:
    """Remove only Trace-owned hook entries while preserving the host's other settings."""
    if not path.is_file():
        return
    original = _load_json(path)
    if not isinstance(original.get("hooks"), dict):
        return
    cleaned = _strip_commands(original)
    if cleaned == original:
        return
    if not any(cleaned.get("hooks", {}).values()):
        cleaned.pop("hooks", None)
    _atomic_write(path, json.dumps(cleaned, indent=2) + "\n")


def hook_files(source: Path) -> list[Path]:
    """The Python files shipped together from the canonical hook directory."""
    return sorted(path for path in source.glob("*.py") if path.is_file())


def install_hooks(project: Path, script_src: Path, agents: set[str] | None = None, *, mode: str = "standard") -> list[str]:
    """Copy the hook adapters and their siblings.

    Re-running replaces outdated adapters. sessionEnd is Cursor's
    session-end trigger because headless cursor-agent does not fire stop.
    """
    dest_dir = project / ".trace" / "hooks"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for src in hook_files(script_src.parent):
        dest = dest_dir / src.name
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        dest.chmod(0o755)
    enqueue = dest_dir / "enqueue.py"
    cue = dest_dir / "cue_context.py"
    # The shared runtime's interpreter is stable across uv cache cleanups;
    # the interpreter running this installer may be a temporary uv archive.
    runtime_python = Path.home() / ".trace" / "runtime" / "venv" / "bin" / "python"
    python = shlex.quote(str(runtime_python if runtime_python.is_file() else sys.executable))
    command = f"{python} {shlex.quote(str(enqueue.resolve()))}"
    start_command = f"{python} {shlex.quote(str(cue.resolve()))}"
    skipped: list[str] = []

    def write(path: Path, text: str) -> None:
        if _git_tracked(project, path):
            skipped.append(str(path.relative_to(project)))
            return
        _atomic_write(path, text)

    has_agents_filter = agents is not None and len(agents) > 0 and "all" not in agents

    if not has_agents_filter or "cursor" in agents or "windsurf" in agents or "copilot" in agents:
        cursor = project / ".cursor" / "hooks.json"
        write(
            cursor,
            json.dumps(_cursor_hooks(_load_json(cursor), command, start_command), indent=2) + "\n",
        )

    if not has_agents_filter or "codex" in agents or "antigravity" in agents:
        codex = project / ".codex" / "hooks.json"
        write(
            codex,
            json.dumps(
                _claude_or_codex_hooks(_load_json(codex), command, start_command, host="codex"),
                indent=2,
            )
            + "\n",
        )

    if not has_agents_filter or "claude" in agents:
        claude = project / ".claude" / ("settings.local.json" if mode == "local" else "settings.json")
        if _claude_plugin_installed():
            # Plugin hooks are the wake-up source; strip project Trace hooks to avoid duplicate Stop rows.
            cleaned = _strip_commands(_load_json(claude) if claude.is_file() else {})
            hooks = cleaned.get("hooks") or {}
            if all(not value for value in hooks.values()):
                cleaned.pop("hooks", None)
            write(claude, json.dumps(cleaned, indent=2) + "\n")
        else:
            write(
                claude,
                json.dumps(
                    _claude_or_codex_hooks(_load_json(claude), command, start_command, host="claude"),
                    indent=2,
                )
                + "\n",
            )

    if has_agents_filter:
        if not {"cursor", "windsurf", "copilot"}.intersection(agents):
            _remove_trace_hooks(project / ".cursor" / "hooks.json")
        if not {"codex", "antigravity"}.intersection(agents):
            _remove_trace_hooks(project / ".codex" / "hooks.json")
        if "claude" not in agents:
            _remove_trace_hooks(project / ".claude" / "settings.local.json")
            _remove_trace_hooks(project / ".claude" / "settings.json")
        elif mode == "local":
            _remove_trace_hooks(project / ".claude" / "settings.json")
        else:
            _remove_trace_hooks(project / ".claude" / "settings.local.json")
    return skipped


def remove_hooks(project: Path) -> None:
    for rel in (".cursor/hooks.json", ".codex/hooks.json", ".claude/settings.local.json", ".claude/settings.json"):
        path = project / rel
        if not path.is_file():
            continue
        cleaned = _strip_commands(_load_json(path))
        hooks = cleaned.get("hooks") or {}
        empty = all(not value for value in hooks.values())
        if empty:
            cleaned.pop("hooks", None)
        _atomic_write(path, json.dumps(cleaned, indent=2) + "\n")
    # Project hook copies are inside .trace and are protected Trace state.
    # Remove host references; retain the inert copies with project records.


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
    script_src: Path,
    agents: set[str] | None = None,
    *,
    mode: str = "standard",
    ownership: tuple[list[str], list[str]] | None = None,
) -> str:
    project = project.expanduser().resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if opted_out(project):
        return f"opt-out present at {project}/.trace/opt-out; left rules and hooks off"
    if mode not in {"local", "standard"}:
        raise ValueError(f"mode must be local|standard, got {mode!r}")
    created_paths, created_dirs = ownership or _project_install_ownership(project)
    # Standard: tracked AGENTS.md / CLAUDE.md / .cursor/rules.
    # Local: untracked CLAUDE.local.md / AGENTS.local.md / .claude/rules / .cursor/rules + exclude.
    if mode == "standard":
        install_rules(project, agents)
    else:
        install_local_rules(project, agents)
    install_project_cli(project, ROOT, agents, mode)
    skipped_hooks = install_hooks(project, script_src, agents, mode=mode)
    ensure_exclude(project)
    write_project_manifest(project, ROOT, agents, mode, created_paths, created_dirs)
    drained = 0
    try:
        from trace_runtime.hook_queue import handoff_stranded  # noqa: E402

        drained = len(handoff_stranded(project))
    except Exception:
        drained = 0
    # Default preferences (clean up with consent). Migrates legacy mode file.
    from trace_runtime.preferences import load_preferences, preferences_path, write_preferences  # noqa: E402

    prefs_file = preferences_path(project)
    if not prefs_file.is_file():
        load_preferences(project, migrate=True)
        if not prefs_file.is_file():
            write_preferences(project, mode="default", suppressed_items=[])
    agent_msg = f" for {', '.join(sorted(agents))}" if agents and "all" not in agents else ""
    rule_msg = " and rules" if mode == "standard" else " and local rules"
    trust = ""
    installs_codex = agents is None or "all" in agents or "codex" in agents or "antigravity" in agents
    if installs_codex:
        hook_path = project / ".trace" / "hooks" / "enqueue.py"
        trust = "\n" + CODEX_TRUST_NOTE.replace("<absolute-hook-path>", str(hook_path.resolve()))
    drain_msg = f"; handed off {drained} queued cue(s)" if drained else ""
    skip_msg = (f"\nleft committed hook files unchanged (they would get this machine's paths): "
                f"{', '.join(skipped_hooks)}; global hooks cover these hosts") if skipped_hooks else ""
    return f"wired {mode} hooks{rule_msg} in {project}{agent_msg}{drain_msg}{skip_msg}{trust}"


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

    # Project hook adapters are installed from this source tree; preserve edited copies.
    hook_source = ROOT / "plugins" / "trace" / "hooks"
    for source in sorted(hook_source.glob("*.py")):
        dest = project / ".trace" / "hooks" / source.name
        if dest.is_file() and dest.read_bytes() == source.read_bytes():
            _trash_owned(project, dest.relative_to(project).as_posix())
    shim = project / ".trace" / "bin" / "tracectl"
    if shim.is_symlink() and shim.readlink().as_posix() == "../skills/trace_runtime/scripts/tracectl":
        _trash_owned(project, shim.relative_to(project).as_posix())
    manifest_path = project / ".trace" / "skills" / "trace_runtime" / "INSTALL-MANIFEST.json"
    if manifest_path.is_file():
        _trash_owned(project, manifest_path.relative_to(project).as_posix())

    for top in (project / ".trace" / "skills", project / ".trace" / "hooks", project / ".trace" / "bin"):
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
        elif relative.endswith(".json"):
            try:
                data = _load_json(path)
                hooks = data.get("hooks") or {}
                text = "{}" if set(data) <= {"hooks", "version"} and not any(hooks.values()) else json.dumps(_strip_commands(data))
            except (OSError, ValueError):
                continue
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
    remove_hooks(project)
    _remove_owned_install(project, install_manifest, unchanged_created)
    return f"removed Trace rules and hooks from {project}"


def opt_out(project: Path) -> str:
    unwire(project)
    marker = project / ".trace" / "opt-out"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("opt-out\n", encoding="utf-8")
    return f"opted out {project}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install or remove the Trace project rule and hooks")
    parser.add_argument("--project", required=True)
    parser.add_argument("--agents", help="Comma-separated coding agents (e.g. cursor,claude)")
    parser.add_argument("--host", help="Agent host (e.g. cursor, codex, claude, all)")
    parser.add_argument(
        "--mode",
        choices=("local", "standard"),
        default="standard",
        help="local: hooks+exclude+untracked local rules; standard: tracked AGENTS.md/CLAUDE.md/rules",
    )
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--opt-out", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--created-paths-json")
    parser.add_argument("--created-dirs-json")
    args = parser.parse_args(argv)
    project = Path(args.project).expanduser()
    script = ROOT / "plugins" / "trace" / "hooks" / "enqueue.py"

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
        print(wire(project, script, selected_agents, mode=args.mode, ownership=ownership))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
