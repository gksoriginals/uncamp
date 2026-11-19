#!/usr/bin/env python3
"""Project rule line and stop/session-end hooks.

Idempotent and removable. Hooks only point at skills/hooks/enqueue.py.
A project with .trace/opt-out does not get the rule or the hooks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

START = "<!-- trace-rule:start -->"
END = "<!-- trace-rule:end -->"
RULE = (
    "Use Trace's hygienic setup, session-end cleanup and memory writer during project-work "
    "storage changes. Read `.trace/preferences.json`: Discovery means investigate and write "
    "Item / Actions only — never Trash; Full may Trash after consent. Honor suppressed items; "
    "never act on paths under `.trace/` itself. Read the item's full plain-language instruction "
    "and relevant history; use harness judgment rather than a fixed action recipe. Follow "
    "explicit user instructions within their scope and conditions, including approved recurring "
    "actions; clarify material uncertainty without repeating valid consent. Save revised "
    "instructions and actual outcomes before ending; persist unanswered choices in Decide-later "
    "for the app decision bell. Use the trace skill (/trace) to show the same Item / Actions "
    "table or discuss an item. Preserve history, evidence, protected paths, fresh fingerprint "
    "checks and Trash-only cleanup. Hooks only enqueue hints; do not wait for them to "
    "investigate or write memory."
)

BLOCK = f"{START}\n## Trace\n\n{RULE}\n{END}\n"
ENQUEUE = ".trace/hooks/enqueue.py"
HOOK_MARK = ".trace/hooks/enqueue.py"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _upsert(text: str) -> str:
    if START in text and END in text:
        pre, rest = text.split(START, 1)
        _, post = rest.split(END, 1)
        return pre + BLOCK + post.lstrip("\n")
    if "trace-memory-writer" in text or "trace-hygienic-setup" in text:
        return text.rstrip() + "\n\n" + BLOCK
    body = text.rstrip()
    if not body:
        return BLOCK
    return body + "\n\n" + BLOCK


def _strip(text: str) -> str:
    if START not in text or END not in text:
        return text
    pre, rest = text.split(START, 1)
    _, post = rest.split(END, 1)
    merged = (pre.rstrip() + "\n" + post.lstrip("\n")).strip()
    return (merged + "\n") if merged else ""


def _cursor_rule(path: Path) -> None:
    front = (
        "---\n"
        "description: When to use Trace skills, even if the user did not name Trace.\n"
        "alwaysApply: true\n"
        "---\n\n"
    )
    _atomic_write(path, front + BLOCK)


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


def remove_rules(project: Path) -> None:
    for rel in ("AGENTS.md", "CLAUDE.md"):
        path = project / rel
        if not path.is_file():
            continue
        stripped = _strip(path.read_text(encoding="utf-8"))
        if stripped.strip():
            _atomic_write(path, stripped if stripped.endswith("\n") else stripped + "\n")
        else:
            path.unlink()
    rule = project / ".cursor" / "rules" / "trace.mdc"
    if rule.is_file() and START in rule.read_text(encoding="utf-8"):
        rule.unlink()


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _is_ours(command: str) -> bool:
    return HOOK_MARK in command


def _cursor_hooks(data: dict, command: str) -> dict:
    data = dict(data)
    data["version"] = data.get("version") or 1
    hooks = dict(data.get("hooks") or {})
    for event in ("stop", "sessionEnd"):
        kept = [item for item in (hooks.get(event) or []) if not _is_ours(str(item.get("command", "")))]
        kept.append({"command": command})
        hooks[event] = kept
    data["hooks"] = hooks
    return data


def _claude_or_codex_hooks(data: dict, command: str) -> dict:
    data = dict(data)
    hooks = dict(data.get("hooks") or {})
    for event in ("Stop", "SessionEnd"):
        groups = []
        for group in hooks.get(event) or []:
            inner = [item for item in (group.get("hooks") or []) if not _is_ours(str(item.get("command", "")))]
            if inner:
                group = dict(group)
                group["hooks"] = inner
                groups.append(group)
        groups.append({"hooks": [{"type": "command", "command": command, "timeout": 3}]})
        hooks[event] = groups
    data["hooks"] = hooks
    return data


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


def install_hooks(project: Path, script_src: Path, agents: set[str] | None = None) -> None:
    dest = project / ENQUEUE
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(script_src.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)
    command = f"python3 {dest.resolve()}"
    has_agents_filter = agents is not None and len(agents) > 0 and "all" not in agents

    if not has_agents_filter or "cursor" in agents or "windsurf" in agents or "copilot" in agents:
        cursor = project / ".cursor" / "hooks.json"
        _atomic_write(cursor, json.dumps(_cursor_hooks(_load_json(cursor), command), indent=2) + "\n")

    if not has_agents_filter or "codex" in agents or "antigravity" in agents:
        codex = project / ".codex" / "hooks.json"
        _atomic_write(codex, json.dumps(_claude_or_codex_hooks(_load_json(codex), command), indent=2) + "\n")

    if not has_agents_filter or "claude" in agents:
        claude = project / ".claude" / "settings.local.json"
        _atomic_write(claude, json.dumps(_claude_or_codex_hooks(_load_json(claude), command), indent=2) + "\n")


def remove_hooks(project: Path) -> None:
    for rel in (".cursor/hooks.json", ".codex/hooks.json", ".claude/settings.local.json"):
        path = project / rel
        if not path.is_file():
            continue
        cleaned = _strip_commands(_load_json(path))
        hooks = cleaned.get("hooks") or {}
        empty = all(not value for value in hooks.values())
        if empty and rel.endswith("hooks.json"):
            path.unlink()
        else:
            _atomic_write(path, json.dumps(cleaned, indent=2) + "\n")
    script = project / ENQUEUE
    if script.is_file():
        script.unlink()


def opted_out(project: Path) -> bool:
    return (project / ".trace" / "opt-out").is_file()


def ensure_exclude(project: Path) -> None:
    exclude = project / ".git" / "info" / "exclude"
    if not exclude.parent.is_dir():
        return
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if not exclude.is_file():
        exclude.write_text(".trace/\n", encoding="utf-8")
        return
    lines = exclude.read_text(encoding="utf-8").splitlines()
    if ".trace/" not in lines:
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write("\n.trace/\n")


def wire(
    project: Path,
    script_src: Path,
    agents: set[str] | None = None,
    *,
    mode: str = "standard",
) -> str:
    if opted_out(project):
        return f"opt-out present at {project}/.trace/opt-out; left rules and hooks off"
    if mode not in {"local", "standard"}:
        raise ValueError(f"mode must be local|standard, got {mode!r}")
    # Local: hooks + exclude + .trace only — no tracked AGENTS.md / CLAUDE.md / rules.
    if mode == "standard":
        install_rules(project, agents)
    install_hooks(project, script_src, agents)
    ensure_exclude(project)
    # Default preferences (discovery until the app flips Full). Migrates legacy mode file.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from shared.preferences import load_preferences, preferences_path, write_preferences  # noqa: E402

    prefs_file = preferences_path(project)
    if not prefs_file.is_file():
        load_preferences(project, migrate=True)
        if not prefs_file.is_file():
            write_preferences(project, mode="discovery", suppressed_items=[])
    agent_msg = f" for {', '.join(sorted(agents))}" if agents and "all" not in agents else ""
    return f"wired {mode} hooks{' and rules' if mode == 'standard' else ''} in {project}{agent_msg}"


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
        help="local: hooks+exclude only; standard: also write tracked rule files",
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
