#!/usr/bin/env python3
"""Project rule line and stop/session-end hooks.

Idempotent and removable. Hooks point at the shared session lifecycle adapters.
A project with .trace/opt-out does not get the rule or the hooks.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import os
import re
import sys
from pathlib import Path

START = "<!-- trace-rule:start v=1.0 -->"
END = "<!-- trace-rule:end -->"
RULE = (
    "Use Trace's hygienic setup, session-end cleanup and memory writer for project-work resource changes. "
    "Linked worktrees share the primary checkout's `.trace/`. Find, decide and record Item / Actions. "
    "Read `.trace/preferences.json`. Session-owned workloads stop by default unless kept. Disk Trash needs "
    "a yes or exact path and fingerprint approval. `record_only` forbids removal. Use the project-local CLI "
    "and exact session ID from SessionStart. Run `tracectl brief` and `tracectl formats` for commands and JSON. "
    "Never read `.trace/sessions` or `.trace/state` files; use `tracectl session-status` and `brief`. "
    "Keep Trace inputs and logs in `.trace/tmp`. Walk locked Item / Actions, honor suppressions and recheck "
    "identity before acting. Ask in the coding harness when ownership or disk consent is unclear. Use /trace "
    "for the table. Hooks measure and close the session. The harness chooses resource discovery and any "
    "approved disk action. Preserve history and protected paths. The user empties macOS Trash."
)

BLOCK = f"{START}\n## Trace\n\n{RULE}\n{END}\n"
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
    """Untracked rule surfaces for --mode local (ADR-0052). Never writes AGENTS.md/CLAUDE.md."""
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
    return ".trace/hooks/" in command or HOOK_MARK in command or "trace-hook" in command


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
    """True when the Trace Claude marketplace/plugin is present (prefer it over project hooks)."""
    if os.environ.get("TRACE_FORCE_PROJECT_HOOKS") == "1":
        return False
    home = Path.home()
    candidates = [
        home / ".claude" / "plugins" / "marketplaces" / "trace-local",
        home / ".claude" / "plugins" / "cache" / "trace-local",
    ]
    for path in candidates:
        if path.exists():
            return True
    for root in (home / ".claude" / "plugins",):
        if not root.is_dir():
            continue
        for plugin in root.rglob("plugin.json"):
            try:
                text = plugin.read_text(encoding="utf-8")
            except OSError:
                continue
            if '"name": "trace"' in text or '"name":"trace"' in text:
                return True
    return False


def _strip_commands(data: dict) -> dict:
    data = dict(data)
    hooks = dict(data.get("hooks") or {})
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        if groups and isinstance(groups[0], dict) and "command" in groups[0] and "hooks" not in groups[0]:
            hooks[event] = [item for item in groups if not _is_ours(str(item.get("command", "")))]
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
            hooks[event] = kept
    data["hooks"] = hooks
    return data


def hook_files(source: Path) -> list[Path]:
    """The Python files shipped together from the canonical hook directory."""
    return sorted(path for path in source.glob("*.py") if path.is_file())


def install_hooks(project: Path, script_src: Path, agents: set[str] | None = None, *, mode: str = "standard") -> None:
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
    command = f"python3 {shlex.quote(str(enqueue.resolve()))}"
    start_command = f"python3 {shlex.quote(str(cue.resolve()))}"
    has_agents_filter = agents is not None and len(agents) > 0 and "all" not in agents

    if not has_agents_filter or "cursor" in agents or "windsurf" in agents or "copilot" in agents:
        cursor = project / ".cursor" / "hooks.json"
        _atomic_write(
            cursor,
            json.dumps(_cursor_hooks(_load_json(cursor), command, start_command), indent=2) + "\n",
        )

    if not has_agents_filter or "codex" in agents or "antigravity" in agents:
        codex = project / ".codex" / "hooks.json"
        _atomic_write(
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
            _atomic_write(claude, json.dumps(cleaned, indent=2) + "\n")
        else:
            _atomic_write(
                claude,
                json.dumps(
                    _claude_or_codex_hooks(_load_json(claude), command, start_command, host="claude"),
                    indent=2,
                )
                + "\n",
            )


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
        if empty and rel.endswith("hooks.json"):
            path.unlink()
        else:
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


def install_project_cli(project: Path, source: Path, agents: set[str] | None, mode: str) -> None:
    from shared.install_manifest import SKILLS, retire_project_modules, write_manifest

    skills = project / ".trace" / "skills"
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", ".DS_Store")
    for name in ("shared", *SKILLS):
        dest = skills / ("trace-shared" if name == "shared" else name)
        shutil.copytree(source / name, dest, dirs_exist_ok=True, ignore=ignore)
    retire_project_modules(source / "shared", skills / "trace-shared")
    shim = project / ".trace" / "bin" / "tracectl"
    shim.parent.mkdir(parents=True, exist_ok=True)
    if not shim.is_symlink():
        shim.symlink_to("../skills/trace-shared/scripts/tracectl")
    (project / ".trace" / "tmp").mkdir(exist_ok=True)
    reinstall = ["python3", str(source / "install_project.py"), "--project", str(project), "--mode", mode]
    if agents:
        reinstall += ["--agents", ",".join(sorted(agents))]
    write_manifest(source, skills, SKILLS, reinstall)


def wire(
    project: Path,
    script_src: Path,
    agents: set[str] | None = None,
    *,
    mode: str = "standard",
) -> str:
    project = project.expanduser().resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if opted_out(project):
        return f"opt-out present at {project}/.trace/opt-out; left rules and hooks off"
    if mode not in {"local", "standard"}:
        raise ValueError(f"mode must be local|standard, got {mode!r}")
    # Standard: tracked AGENTS.md / CLAUDE.md / .cursor/rules.
    # Local: untracked CLAUDE.local.md / AGENTS.local.md / .claude/rules / .cursor/rules + exclude.
    if mode == "standard":
        install_rules(project, agents)
    else:
        install_local_rules(project, agents)
    install_project_cli(project, script_src.parent.parent, agents, mode)
    install_hooks(project, script_src, agents, mode=mode)
    ensure_exclude(project)
    drained = 0
    try:
        from shared.hook_queue import handoff_stranded  # noqa: E402

        drained = len(handoff_stranded(project))
    except Exception:
        drained = 0
    # Default preferences (clean up with consent). Migrates legacy mode file.
    from shared.preferences import load_preferences, preferences_path, write_preferences  # noqa: E402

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
    return f"wired {mode} hooks{rule_msg} in {project}{agent_msg}{drain_msg}{trust}"


def unwire(project: Path) -> str:
    remove_rules(project)
    remove_hooks(project)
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
    args = parser.parse_args(argv)
    project = Path(args.project).expanduser()
    script = Path(__file__).resolve().parent / "hooks" / "enqueue.py"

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
        print(wire(project, script, selected_agents, mode=args.mode))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
