"""Versioned machine-readable CLI and data-driven host onboarding."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from .install_manifest import SKILLS

CONTRACT_VERSION = "1.3"
CLI_ERROR_SCHEMA = {
    "type": "object",
    "required": ["code", "message"],
    "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
    "additionalProperties": True,
}
CLI_CONTRACT_SCHEMAS = {
    "doctor": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace doctor",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "missing", "fixes"],
        "properties": {
            "contract": {"const": "trace.cli/doctor"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "missing": {"type": "array", "items": {"type": "string"}},
            "fixes": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "init": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace init result",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "actions"],
        "properties": {
            "contract": {"const": "trace.cli/init"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "status": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace status",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "projects", "sessions",
                     "open_sessions", "decide_later_count", "totals"],
        "properties": {
            "contract": {"const": "trace.cli/status"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "projects": {"type": "array"}, "sessions": {"type": "array"},
            "open_sessions": {"type": "integer"}, "decide_later_count": {"type": "integer"},
            "totals": {"type": "object"}, "items": {"type": "array"},
            "decide_later": {"type": "array"}, "activity": {"type": "array"},
        },
        "additionalProperties": True,
    },
    "uninstall": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace uninstall",
        "type": "object",
        "required": ["contract", "contract_version", "status", "actions"],
        "properties": {
            "contract": {"const": "trace.cli/uninstall"}, "contract_version": {"const": "1.3"},
            "status": {"enum": ["uninstalled", "dry-run", "error"]},
            "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "prefs": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace project preferences",
        "type": "object",
        "required": ["contract", "contract_version", "status", "project", "preferences"],
        "properties": {
            "contract": {"const": "trace.cli/prefs"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "project": {"type": "string"},
            "preferences": {"type": "object"}, "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "run": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace run",
        "type": "object", "required": ["contract", "contract_version", "status", "run_id"],
        "properties": {"contract": {"const": "trace.cli/run"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "run_id": {"type": "string"}},
        "additionalProperties": True,
    },
    "projects": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace projects",
        "type": "object", "required": ["contract", "contract_version", "status", "projects", "discoveries"],
        "properties": {"contract": {"const": "trace.cli/projects"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "projects": {"type": "array"}, "discoveries": {"type": "array"}},
        "additionalProperties": True,
    },
    "memory": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace memory update",
        "type": "object", "required": ["contract", "contract_version", "status", "item", "event_id"],
        "properties": {"contract": {"const": "trace.cli/memory"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "item": {"type": "string"}, "event_id": {"type": "string"}},
        "additionalProperties": True,
    },
}

# Success payload fields remain required for successful responses. Error
# responses use the same command contract/version envelope and this shared
# error shape instead.
for _schema in CLI_CONTRACT_SCHEMAS.values():
    _success_required = _schema["required"]
    _schema["required"] = ["contract", "contract_version", "status"]
    _schema["$defs"] = {"error": CLI_ERROR_SCHEMA}
    _schema["allOf"] = [{
        "if": {"properties": {"status": {"const": "error"}}, "required": ["status"]},
        "then": {"required": ["error"], "properties": {"error": {"$ref": "#/$defs/error"}}},
        "else": {"required": _success_required},
    }]


def _contract_error(name: str, code: str, message: str, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"contract": f"trace.cli/{name}", "contract_version": CONTRACT_VERSION,
                          "status": "error", "error": {"code": code, "message": message}},
                         ensure_ascii=False))
    else:
        print(f"tracectl {name}: error: {message}", file=sys.stderr)


class _ContractArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        args = sys.argv[1:]
        command = next((arg for arg in args if arg in CLI_CONTRACT_SCHEMAS), None)
        if command and "--json" in args:
            _contract_error(command, "invalid_request", message, as_json=True)
            raise SystemExit(2)
        super().error(message)
RULE_START = "<!-- trace-rule:start v=1.0 -->"
RULE_END = "<!-- trace-rule:end -->"


def _prompt_text(name: str) -> str:
    for path in (Path(__file__).resolve().parent / "agent-rules" / name,
                 Path(__file__).resolve().parents[2] / "agent-rules" / name):
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(f"Trace prompt is missing: {name}")


RULE_TEXT = _prompt_text("cli-project-rule.md")
RULE_BLOCK = f"{RULE_START}\n## Trace\n\n{RULE_TEXT}\n{RULE_END}"

# Host detection and capability differences are contracts, not resource policy.
HOSTS = {
    # Adapter paths and hook mechanism are data so capability changes do not
    # create another host-specific installer module.
    "codex": {"bins": ("codex",), "dirs": (".codex",), "apps": ("Codex.app",), "rules": (".codex/AGENTS.md",), "tier": "Tier 1", "hook": "codex"},
    "claude": {"bins": ("claude",), "dirs": (".claude",), "apps": ("Claude.app",), "rules": (".claude/CLAUDE.md",), "tier": "Tier 1", "hook": "claude"},
    "cursor": {"bins": ("cursor-agent", "agent"), "dirs": (".cursor",), "apps": ("Cursor.app",), "rules": (), "tier": "Tier 1", "hook": "cursor"},
    "antigravity": {"bins": ("agy",), "dirs": (".gemini/config",), "apps": ("Antigravity.app",), "rules": (".gemini/AGENTS.md", ".gemini/GEMINI.md", ".gemini/config/AGENTS.md"), "tier": "Tier 1", "hook": "antigravity"},
    "gemini": {"bins": ("gemini",), "dirs": (".gemini",), "apps": (), "rules": (".gemini/GEMINI.md",), "tier": "Tier 1", "hook": "gemini"},
    "copilot": {"bins": ("copilot",), "dirs": (".copilot",), "apps": ("Visual Studio Code.app",), "rules": (".copilot/copilot-instructions.md",), "tier": "Tier 1 (hooks preview)", "hook": "copilot"},
    "devin": {"bins": (), "dirs": (".devin", ".codeium/windsurf"), "apps": ("Windsurf.app", "Devin.app"), "rules": (".devin/global_rules.md", ".devin/rules/trace.md"), "tier": "Tier 1 (start fallback)", "hook": "devin"},
    "cline": {"bins": ("cline",), "dirs": (".cline",), "apps": (), "rules": (".agents/AGENTS.md",), "tier": "Tier 1 (hooks opt-in)", "hook": "cline"},
    "roo": {"bins": (), "dirs": (".roo",), "apps": (), "rules": (".roo/rules/trace.md",), "tier": "Tier 2"},
    "amp": {"bins": ("amp",), "dirs": (".config/amp",), "apps": (), "rules": (".config/agents/AGENTS.md",), "tier": "Tier 1 (agent.end fallback)", "hook": "amp"},
    "opencode": {"bins": ("opencode",), "dirs": (".config/opencode",), "apps": (), "rules": (".config/opencode/AGENTS.md",), "tier": "Tier 1 (next-start fallback)", "hook": "opencode"},
    "aider": {"bins": ("aider",), "dirs": (), "apps": (), "rules": (".aider/AGENTS.md",), "tier": "Tier 3"},
    "goose": {"bins": ("goose",), "dirs": (".config/goose",), "apps": ("Goose.app",), "rules": (".config/goose/AGENTS.md",), "tier": "Tier 1", "hook": "goose"},
    "kiro": {"bins": ("kiro-cli",), "dirs": (".kiro",), "apps": ("Kiro.app",), "rules": (".kiro/steering/trace.md",), "tier": "Tier 1 (SessionEnd CLI V3)", "hook": "kiro"},
    "zed": {"bins": (), "dirs": (".config/zed",), "apps": ("Zed.app",), "rules": (".config/zed/AGENTS.md",), "tier": "Tier 2"},
    "junie": {"bins": ("junie",), "dirs": (".junie",), "apps": (), "rules": (), "tier": "Tier 1 (EA hooks)", "hook": "junie"},
    "factory": {"bins": ("droid",), "dirs": (".factory",), "apps": (), "rules": (".factory/AGENTS.md",), "tier": "Tier 1", "hook": "factory"},
}


def contract(name: str, **data) -> dict:
    return {"contract": f"trace.cli/{name}", "contract_version": CONTRACT_VERSION, **data}


def _version(binary: str) -> str | None:
    try:
        result = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=1.5)
        lines = (result.stdout or result.stderr).strip().splitlines()
        return lines[0][:120] if result.returncode == 0 and lines else None
    except (OSError, subprocess.SubprocessError):
        return None


def detect_hosts(home: Path, *, app_root: Path = Path("/Applications")) -> dict:
    opted_out = load_host_opt_outs(home)
    manifest = read_host_manifest(home)
    found = {}
    for name, adapter in HOSTS.items():
        executable = next((shutil.which(binary) for binary in adapter["bins"] if shutil.which(binary)), None)
        # The user's current Claude installation is deliberately opted out;
        # do not inspect ~/.claude or its settings during detection.
        config = None if name == "claude" else next((home / path for path in adapter["dirs"] if (home / path).exists()), None)
        apps = [str(app_root / app) for app in adapter["apps"] if (app_root / app).exists()]
        removed = name != "claude" and name in manifest.get("hosts", []) and not host_has_install(home, name)
        disabled = name in opted_out or removed
        detected = bool(executable or config or apps)
        missing = []
        hook_text = ""
        for relative in (() if name == "claude" else adapter["rules"]):
            if detected and not disabled and not has_rule_block(home / relative):
                missing.append(f"Trace rule block missing at {relative}")
        hook_config = _host_hook_path(name, home) if adapter.get("hook") and name != "claude" else None
        if detected and not disabled and adapter.get("hook") and name != "claude" and not host_hooks_configured(name, home):
            missing.append(f"lifecycle hooks missing at {hook_config or _global_hook_shim(home)}")
        found[name] = {"detected": detected, "executable": executable,
                       "version": _version(executable) if executable and name != "claude" else None,
                       "config_dir": str(config) if config else None, "apps": apps,
                       "tier": "disabled" if disabled else adapter["tier"] if detected else "not-detected",
                       "disabled_reason": "user-opt-out" if name in opted_out else "Trace install files were removed by the user" if removed else None,
                       "disabled": disabled, "hook_config": str(hook_config) if hook_config else None,
                       "hooks": "unverified" if name == "claude" and not disabled else "configured" if hook_config and host_hooks_configured(name, home) else "disabled" if disabled else "not-applicable",
                       "missing": missing,
                       "fix": f"tracectl init --host {name}" if missing or removed else None}
    return found


def load_host_opt_outs(home: Path) -> set[str]:
    try:
        value = json.loads((home / ".trace" / "host-opt-outs.json").read_text(encoding="utf-8"))
        opted = set(value.get("hosts", []))
    except (OSError, ValueError, AttributeError, TypeError):
        opted = set()
    opted.update(p.strip().lower() for p in os.environ.get("TRACE_DISABLED_HOSTS", "").split(",") if p.strip())
    return opted


def read_host_optouts_only(path: Path) -> set[str]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return set(value.get("hosts", []))
    except (OSError, ValueError, AttributeError, TypeError):
        return set()


def read_host_manifest(home: Path) -> dict:
    try:
        data = json.loads((home / ".trace" / "install-manifest.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def host_has_install(home: Path, host: str) -> bool:
    if host == "claude": return True  # Claude's private config tree is intentionally not inspected.
    adapter = HOSTS[host]
    if any((home / relative / "trace-shared").is_dir() for relative in _skills_roots(host)):
        return True
    if any(has_rule_block(home / relative) for relative in adapter["rules"]):
        return True
    return bool(adapter.get("hook") and host_hooks_configured(host, home))


def has_rule_block(path: Path) -> bool:
    try: return "trace-rule:start" in path.read_text(encoding="utf-8") and "trace-rule:end" in path.read_text(encoding="utf-8")
    except OSError: return False


_BLOCK_RE = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->.*?<!-- trace-rule:end -->", re.S)


def upsert_rule(path: Path) -> None:
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    block = RULE_BLOCK
    if path.suffix == ".mdc":
        frontmatter = "---\ndescription: Trace session resource lifecycle\nalwaysApply: true\n---\n\n"
        if not old.startswith("---\n"): old = frontmatter + old
    updated = _BLOCK_RE.sub(lambda _: block, old, count=1) if _BLOCK_RE.search(old) else (old.rstrip() + "\n\n" if old.strip() else "") + block + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated, encoding="utf-8")


def remove_rule(path: Path) -> None:
    if not path.is_file(): return
    result = _BLOCK_RE.sub("", path.read_text(encoding="utf-8"), count=1)
    path.write_text(result, encoding="utf-8")


def _project_rule_paths(host: str) -> tuple[str, ...]:
    return {
        "codex": ("AGENTS.md",), "claude": ("CLAUDE.md",), "cursor": (".cursor/rules/trace.mdc",),
        "antigravity": ("GEMINI.md", "AGENTS.md", ".agents/rules/trace.md"), "gemini": ("GEMINI.md",),
        "copilot": (".github/copilot-instructions.md", "AGENTS.md"), "devin": ("AGENTS.md", ".devin/rules/trace.md"),
        "cline": (".clinerules/trace.md", "AGENTS.md"), "roo": (".roo/rules/trace.md",),
        "amp": ("AGENTS.md",), "opencode": ("AGENTS.md",), "aider": ("AGENTS.md",),
        "goose": ("AGENTS.md",), "kiro": (".kiro/steering/trace.md",), "zed": ("AGENTS.md",),
        "junie": (".junie/AGENTS.md", "AGENTS.md"), "factory": ("AGENTS.md",),
    }[host]


def _source_root() -> Path:
    package = Path(__file__).resolve().parent
    candidates: list[Path] = []
    try:
        manifest = json.loads((package / "INSTALL-MANIFEST.json").read_text(encoding="utf-8"))
        candidates.append(Path(manifest["source"]).expanduser())
    except (OSError, ValueError, KeyError, TypeError):
        pass
    marker = Path.home() / ".trace" / "skills_source.txt"
    try:
        candidates.append(Path(marker.read_text(encoding="utf-8").strip()).expanduser())
    except OSError:
        pass
    candidates.append(Path(__file__).resolve().parents[2])
    for candidate in candidates:
        if (candidate / "shared" / "VERSION").is_file() and (candidate / "install_project.py").is_file():
            candidate = candidate.parent  # pre-separation skills/ source root
        if ((candidate / "runtime/shared/VERSION").is_file()
                and (candidate / "scripts/install_project.py").is_file()
                and (candidate / "integrations/hooks/enqueue.py").is_file()):
            return candidate.resolve()
    # Preserve helper-only installs: callers already have their own fallback
    # for operations that require the source checkout.
    return Path(__file__).resolve().parents[2]


def _shared_root(source: Path | None = None) -> Path:
    source = source or _source_root()
    return source / "runtime/shared" if (source / "runtime/shared/VERSION").is_file() else source / "trace-shared"


def _skills_roots(host: str) -> list[str]:
    return {
        "codex": [".agents/skills"], "cursor": [".cursor/skills"], "claude": [".claude/skills"],
        "antigravity": [".agents/skills", ".gemini/config/skills"], "gemini": [".gemini/skills", ".agents/skills"],
        "copilot": [".copilot/skills", ".agents/skills"], "devin": [".codeium/windsurf/skills", ".agents/skills"],
        "cline": [".cline/skills", ".agents/skills"], "roo": [".roo/skills", ".agents/skills"],
        "amp": [".config/agents/skills", ".agents/skills"], "opencode": [".config/opencode/skills", ".agents/skills"],
        "aider": [], "goose": [".agents/skills"], "kiro": [".kiro/skills"], "zed": [".agents/skills"],
        "junie": [".junie/skills"], "factory": [".factory/skills", ".agents/skills"],
    }[host]


def init_hosts(hosts: list[str], home: Path, *, dry_run: bool, skills: list[str] | None = None) -> list[str]:
    source, actions, installed_hosts = _source_root(), [], []
    selected_skills = list(SKILLS if skills is None else skills)
    unknown_skills = set(selected_skills) - set(SKILLS)
    if unknown_skills:
        raise ValueError("unknown Trace skill(s): " + ", ".join(sorted(unknown_skills)))
    for host in hosts:
        try:
            optouts = set(json.loads((home / ".trace" / "host-opt-outs.json").read_text(encoding="utf-8")).get("hosts", []))
        except (OSError, ValueError, AttributeError):
            optouts = set()
        optouts.update(part.strip().lower() for part in os.environ.get("TRACE_DISABLED_HOSTS", "").split(",") if part.strip())
        if host in optouts:
            actions.append(f"skipped {host}: ~/.trace/host-opt-outs.json disables this host"); continue
        installed_hosts.append(host)
        for relative in _skills_roots(host):
            target = home / relative
            for skill in selected_skills:
                if not dry_run:
                    target.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(source / "skills" / skill, target / skill, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
                actions.append(f"{'would install' if dry_run else 'installed'} {host} skill {skill} -> {target / skill}")
            if not dry_run:
                shutil.copytree(_shared_root(source), target / "trace-shared", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
                shutil.copytree(source / "agent-rules", target / "trace-shared" / "agent-rules", dirs_exist_ok=True)
        for relative_rule in HOSTS[host]["rules"]:
            path = home / relative_rule
            if not dry_run: upsert_rule(path)
            actions.append(f"{'would configure' if dry_run else 'configured'} {host} rule -> {path}")
        if host == "aider":
            config = home / ".aider.conf.yml"
            if not dry_run:
                config.parent.mkdir(parents=True, exist_ok=True)
                current = config.read_text(encoding="utf-8") if config.is_file() else ""
                if f"read: {home / '.aider/AGENTS.md'}" not in current:
                    config.write_text(current.rstrip() + ("\n" if current else "") + f"read: {path}\n", encoding="utf-8")
            actions.append(f"{'would configure' if dry_run else 'configured'} aider rule include -> {config}")
    source_cli = _shared_root(source) / "scripts" / "tracectl"
    cli_dest = home / ".local" / "bin" / "tracectl"
    if not dry_run:
        cli_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_cli, cli_dest); cli_dest.chmod(0o755)
        marker = home / ".trace" / "skills_source.txt"; marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(source) + "\n", encoding="utf-8")
    actions.append(f"{'would install' if dry_run else 'installed'} CLI -> {cli_dest}")
    if "cursor" in hosts and (source / "plugins" / "cursor").is_dir():
        source_plugin, target = source / "plugins" / "cursor", home / ".cursor" / "plugins" / "local" / "trace"
        if not dry_run:
            for item in (".cursor-plugin", "hooks", "rules"):
                src = source_plugin / item
                if src.is_dir(): shutil.copytree(src, target / item, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} Cursor plugin -> {target}")
    if any(name in hosts for name in ("codex", "claude")) and (source / "plugins" / "marketplaces" / "trace").is_dir():
        source_plugin, target = source / "plugins" / "marketplaces" / "trace", home / ".trace-plugins" / "marketplace"
        if not dry_run: shutil.copytree(source_plugin, target, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} plugin marketplace -> {target}")
    for host in hosts:
        if not HOSTS[host].get("hook"):
            actions.append(f"{host} rule-only tier; next SessionStart compares the prior baseline")
            continue
        if host == "claude" and host in optouts:
            actions.append("skipped claude hooks: host opt-out is active")
            continue
        config = _host_hook_path(host, home)
        if dry_run:
            actions.append(f"would register global {host} lifecycle hooks -> {config}")
        else:
            _install_host_hooks(host, home)
            actions.append(f"registered global {host} lifecycle hooks -> {config}")
        if host == "cline": actions.append("enable Hooks in Cline settings to activate the installed lifecycle hooks")
    if not dry_run:
        manifest = home / ".trace" / "install-manifest.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        prior = {}
        if manifest.is_file():
            try: prior = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError): prior = {}
        prior.update({"version": "1.0", "hosts": sorted(set(prior.get("hosts", [])) | set(installed_hosts)),
                      "source": str(source), "skill_names": selected_skills})
        manifest.write_text(json.dumps(prior, indent=2) + "\n", encoding="utf-8")
    return actions


def _configure_project_rules(project: Path, hosts: list[str], *, remove: bool = False) -> list[str]:
    actions = []
    for host in hosts:
        for relative in _project_rule_paths(host):
            path = project / relative
            if remove: remove_rule(path)
            else: upsert_rule(path)
            actions.append(f"{'removed' if remove else 'configured'} {host} project rule -> {path}")
        if host == "aider":
            config = project / ".aider.conf.yml"
            line = "read: AGENTS.md"
            current = config.read_text(encoding="utf-8") if config.is_file() else ""
            if remove:
                kept = [entry for entry in current.splitlines() if entry.strip() != line]
                config.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
            elif line not in current.splitlines():
                config.write_text(current.rstrip() + ("\n" if current else "") + line + "\n", encoding="utf-8")
            actions.append(f"{'removed' if remove else 'configured'} aider project rule include -> {config}")
    return actions


def _purge_record_actions(home: Path, project: Path | None, *, dry: bool) -> list[str]:
    paths = [home / ".trace" / relative for relative in (
        "sessions", "hook-queue.jsonl", "index.md", "decide-later.md", "insights.md", "events.jsonl")]
    if project is not None:
        paths.extend(project / ".trace" / relative for relative in (
            "sessions", "memory", "trash-ledger.jsonl", "coverage.jsonl", "decide-later.md", "insights.md"))
    return [_move_to_trash(path, home, dry, purge_records=True) for path in paths if path.exists() or path.is_symlink()]


def _projects(home: Path) -> list[dict]:
    path = home / ".trace" / "index.md"
    if not path.is_file(): return []
    try:
        from .project_root import load_index
        entries = load_index(path).get("projects", [])
    except (OSError, ValueError, TypeError):
        return []
    rows = []
    for entry in entries:
        roots = entry.get("roots") or []
        primary = str(Path(roots[0]).expanduser()) if roots else ""
        root = Path(primary) if primary else None
        prefs = {}
        if root:
            try:
                from .preferences import load_preferences
                prefs = load_preferences(root)
            except (OSError, ValueError, TypeError):
                pass
        rows.append({"id": entry.get("id"), "name": entry.get("display_name"), "display_name": entry.get("display_name"), "path": primary,
                     "roots": roots, "memory_dir": entry.get("memory_dir") or entry.get("memory_log"),
                     "memory_log": entry.get("memory_log") or entry.get("memory_dir"),
                     "exists": root.is_dir() if root else False, "opt_out": bool(entry.get("opt_out")),
                     "mode": (prefs or {}).get("mode", entry.get("mode", "default")),
                     "evidence": ["indexed"]})
    return rows


def _discover_projects(home: Path) -> list[dict]:
    """Discover git roots below persisted user roots; never inspect unrelated home paths."""
    config = _read_app_preferences(home)
    configured = {str(Path(row["path"]).expanduser().resolve()) for row in _projects(home) if row.get("path")}
    dismissed = {str(Path(p).expanduser().resolve()) for p in config.get("dismissed_discoveries", [])}
    found: dict[str, dict] = {}
    for raw in config.get("project_roots", []):
        base = Path(raw).expanduser()
        if not base.is_dir():
            continue
        candidates = [base] if (base / ".git").exists() else []
        if not candidates:
            try:
                candidates = [p for p in base.iterdir() if p.is_dir() and (p / ".git").exists()]
            except OSError:
                candidates = []
        for root in candidates:
            path = str(root.resolve())
            if path in configured or path in dismissed:
                continue
            found[path] = {"id": path, "name": root.name, "path": path,
                           "evidence": ["git-worktree"], "dismissed": False}
    return sorted(found.values(), key=lambda row: row["path"].casefold())


def _app_preferences_path(home: Path) -> Path:
    return home / ".trace" / "app-preferences.json"


def _read_app_preferences(home: Path) -> dict:
    try:
        value = json.loads(_app_preferences_path(home).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _mirror_project_mode(home: Path, root: Path, mode: str) -> None:
    """Keep the user's project index mode as a CLI-owned cache of preferences."""
    from .project_root import default_index_path, load_index
    path = default_index_path(home / ".trace")
    index = load_index(path)
    target = str(root.expanduser().resolve())
    changed = False
    for entry in index.get("projects", []):
        roots = [str(Path(value).expanduser().resolve()) for value in entry.get("roots") or []]
        if target in roots:
            entry["mode"] = mode
            changed = True
    if changed:
        projects = index["projects"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Trace project index. Skills maintain this file. The app reads it.\n\n```json\n" +
                        json.dumps(projects, indent=2, ensure_ascii=False) + "\n```\n", encoding="utf-8")


def _register_project(home: Path, root: Path, mode: str) -> None:
    import hashlib
    from .project_root import default_index_path, upsert_project
    root = root.expanduser().resolve()
    digest = hashlib.sha256(str(root).encode()).hexdigest()[:8]
    memory = root / ".trace" / "memory"
    upsert_project(default_index_path(home / ".trace"), project_id=f"{root.name}-{digest}",
                   memory_dir=memory, display_name=root.name, roots=[str(root)])
    from .preferences import write_preferences
    current = write_preferences(root, configured=True)
    _mirror_project_mode(home, root, current and _read_project_mode(root))


def _read_project_mode(root: Path) -> str:
    from .preferences import load_preferences
    return load_preferences(root).get("mode", "default")


def _unregister_project(home: Path, root: Path) -> None:
    from .project_root import default_index_path, load_index
    root = root.expanduser().resolve()
    path = default_index_path(home / ".trace")
    index = load_index(path)
    projects = [row for row in index.get("projects", [])
                if str(root) not in [str(Path(value).expanduser().resolve()) for value in row.get("roots") or []]]
    if len(projects) != len(index.get("projects", [])):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Trace project index. Skills maintain this file. The app reads it.\n\n```json\n" +
                        json.dumps(projects, indent=2, ensure_ascii=False) + "\n```\n", encoding="utf-8")


def _write_app_preferences(home: Path, value: dict) -> None:
    path = _app_preferences_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _project_surface(root: Path) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    from .memory import current_items, default_memory_dir, read_events
    events = read_events(default_memory_dir(root))
    event_by_id = {event.get("event_id"): event for event in events}
    items = [{**row, "event": event_by_id.get(row.get("event_id"))}
             for row in current_items(events, project_root=root)]
    sessions = []
    for file in (root / ".trace" / "sessions").glob("*.json"):
        if "." in file.stem:
            continue
        try:
            doc = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if doc.get("session_id") != file.stem:
            continue
        health, tokens = doc.get("health") or {}, doc.get("tokens") or {}
        sessions.append({**doc, "project_root": str(root), "open": not bool(doc.get("ended_at"))})
    decisions = []
    decision_file = root / ".trace" / "decide-later.json"
    if decision_file.is_file():
        try:
            payload = json.loads(decision_file.read_text(encoding="utf-8"))
            decisions = [{**item, "project_id": item.get("project_id"), "project_root": str(root)}
                         for item in payload.get("items", []) if item.get("status", "open") in {"open", "planned", "deferred"}]
        except (OSError, ValueError, AttributeError):
            decisions = []
    activity = [{"event_id": e.get("event_id"), "event_type": e.get("event_type"),
                 "title": (e.get("what") or {}).get("name") or e.get("event_type"),
                 "detail": e.get("action") or e.get("why"), "at": (e.get("created") or {}).get("at"),
                 "path": (e.get("what") or {}).get("location"), "project": str(root), "event": e} for e in events]
    activity.sort(key=lambda row: row.get("at") or "", reverse=True)
    ledger = root / ".trace" / "trash-ledger.jsonl"
    reclaimed: dict[str, int] = {}
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                entry = json.loads(line)
                if entry.get("kind") == "trash_move" and entry.get("session_id") and isinstance(entry.get("bytes_moved_to_trash"), int):
                    reclaimed[entry["session_id"]] = reclaimed.get(entry["session_id"], 0) + entry["bytes_moved_to_trash"]
            except (ValueError, AttributeError):
                continue
    for session in sessions:
        session["disk_reclaimed"] = reclaimed.get(session["session_id"])
    sessions.sort(key=lambda row: row.get("started_at") or "", reverse=True)
    return items, sessions, decisions, activity


def status_payload(home: Path, project: Path | None = None) -> dict:
    projects = _projects(home)
    roots = [project] if project else [Path(row["path"]) for row in projects if row["path"] and Path(row["path"]).is_dir()]
    items, activity, detailed_sessions, decisions_rows = [], [], [], []
    for root in roots:
        if not root.is_dir():
            continue
        project_items, project_sessions, project_decisions, project_activity = _project_surface(root)
        items.extend({**row, "project": str(root)} for row in project_items)
        detailed_sessions.extend(project_sessions)
        decisions_rows.extend(project_decisions)
        activity.extend(project_activity)
    sessions = []
    for root in roots:
        for file in (root / ".trace" / "sessions").glob("*.json"):
            if "." in file.stem: continue
            try: doc = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError): continue
            if doc.get("session_id") != file.stem: continue
            health = doc.get("health") or {}; tokens = doc.get("tokens") or {}
            sessions.append({"project": str(root), "session_id": doc.get("session_id"), "host": doc.get("agent"),
                "started_at": doc.get("started_at"), "health": health.get("label"), "back_to_baseline": health.get("passed"),
                "stopped": len(doc.get("stopped", [])), "kept": len(doc.get("kept", [])),
                "disk_reclaimed": None,
                "host_tokens": tokens.get("host"), "trace_tokens": tokens.get("trace"),
                "open": not bool(doc.get("ended_at")), "late_close": bool(doc.get("late_close"))})
    sessions.sort(key=lambda row: row.get("started_at") or "", reverse=True)
    finished = [s for s in sessions if not s["open"] and s["back_to_baseline"] is not None]
    decisions = 0
    for root in roots:
        file = root / ".trace" / "decide-later.md"
        if file.is_file(): decisions += sum(1 for line in file.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip() and not line.startswith("#"))
    disk_reclaimed = 0
    reclaimed_by_session: dict[tuple[str, str], int] = {}
    for root in roots:
        ledger = root / ".trace" / "trash-ledger.jsonl"
        if ledger.is_file():
            for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
                try:
                    row = json.loads(line)
                    if row.get("kind") == "trash_move" and isinstance(row.get("bytes_moved_to_trash"), int):
                        disk_reclaimed += row["bytes_moved_to_trash"]
                        if row.get("session_id"):
                            key = (str(root), str(row["session_id"]))
                            reclaimed_by_session[key] = reclaimed_by_session.get(key, 0) + row["bytes_moved_to_trash"]
                except (ValueError, AttributeError): pass
    for session in sessions:
        key = (session["project"], str(session["session_id"]))
        session["disk_reclaimed"] = reclaimed_by_session.get(key) if key in reclaimed_by_session else None
    if project:
        matched = next((row for row in projects if Path(row.get("path") or "").resolve() == project.resolve()), None)
        if not matched:
            from .preferences import load_preferences
            matched = {"id": str(project), "name": project.name, "path": str(project), "roots": [str(project)],
                       "memory_dir": str(project / ".trace" / "memory"), "exists": project.is_dir(),
                       "opt_out": False, "mode": load_preferences(project).get("mode", "default"), "evidence": ["requested"]}
        projects = [matched]
        decisions = len(decisions_rows)
    app_preferences = _read_app_preferences(home)
    activity.sort(key=lambda row: row.get("at") or "", reverse=True)
    return {"status": "ready", "hosts": detect_hosts(home), "projects": projects, "sessions": (detailed_sessions if project else sessions)[:50],
        "items": items, "decide_later": decisions_rows, "activity": activity[:200],
        "events": [{**row["event"], "trace_project_root": row.get("project")}
                   for row in activity if isinstance(row.get("event"), dict)],
        "discoveries": _discover_projects(home), "app_preferences": app_preferences,
        "open_sessions": sum(s["open"] for s in sessions), "decide_later_count": decisions,
        "totals": {"back_to_baseline": sum(bool(s["back_to_baseline"]) for s in finished), "sessions": len(finished),
            "processes_stopped": sum(s["stopped"] for s in sessions), "disk_reclaimed": disk_reclaimed,
            "avg_trace_tokens": round(sum((s["trace_tokens"] if isinstance(s["trace_tokens"], int) else (s["trace_tokens"] or {}).get("direct_estimate", 0)) for s in sessions) / len(sessions), 2) if sessions else 0}}


def _set_item_memory(project: Path, item_id: str, action: str | None, memory: str | None,
                     base_event_id: str | None) -> dict:
    from datetime import datetime, timezone
    from .memory import current_items, default_memory_dir, read_events, write_events_markdown
    events = read_events(default_memory_dir(project))
    row = next((item for item in current_items(events, project_root=project) if item.get("id") == item_id), None)
    if not row:
        raise ValueError(f"item not found: {item_id}")
    if base_event_id and row.get("event_id") != base_event_id:
        raise ValueError("item changed since it was read; reload before editing")
    previous = next((event for event in events if event.get("event_id") == row["event_id"]), None)
    if not previous:
        raise ValueError("current item revision is missing")
    revised = dict(previous)
    revised["event_id"] = "item-edit-" + os.urandom(12).hex()
    revised["correction_of"] = previous["event_id"]
    revised["created"] = {"at": datetime.now(timezone.utc).isoformat(), "source": "observed"}
    revised["evidence_ids"] = list(dict.fromkeys([*(previous.get("evidence_ids") or []), "cli-memory-set"]))
    revised["agent"] = {**(previous.get("agent") or {}), "harness": "tracectl", "session_id": "app"}
    if action is not None:
        revised["action"] = action
    if memory is not None:
        revised["why"] = memory
    write_events_markdown(default_memory_dir(project), [revised])
    return {"item": item_id, "event_id": revised["event_id"], "previous_event_id": previous["event_id"]}


def _run_command(args, home: Path) -> dict:
    run_dir = home / ".trace" / "app-runs"
    run_dir.mkdir(parents=True, exist_ok=True)
    run_id = getattr(args, "run_id", None) or ("run-" + os.urandom(12).hex())
    state_path = run_dir / f"{run_id}.json"
    if args.run_action == "start":
        if not args.agent or not args.project:
            raise ValueError("run start requires --agent and --project")
        project = args.project.expanduser().resolve()
        prompt = args.prompt or (
            "Review the project using the installed Trace skills. Read preferences and current Item / Actions, "
            "research unfamiliar resources, inspect relevant evidence, and record clear updates with the memory writer. "
            "Ask the user in the coding harness when ownership or disk consent is unclear. Do not enact Trash from this run."
        )
        agents = {"cursor": ["cursor-agent", "-p", prompt], "codex": ["codex", "exec", prompt]}
        command = agents.get(args.agent)
        if command is None:
            raise ValueError(f"headless review is not supported for agent: {args.agent}")
        executable = shutil.which(command[0])
        if not executable:
            raise ValueError(f"agent executable unavailable: {command[0]}")
        log_path = run_dir / f"{run_id}.log"
        with log_path.open("ab") as log:
            proc = subprocess.Popen([executable, *command[1:]], cwd=project, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        state = {"run_id": run_id, "status": "running", "agent": args.agent,
                 "project": str(project), "pid": proc.pid, "process_group": proc.pid,
                 "command": [executable, *command[1:]], "log": str(log_path),
                 "started_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        if args.background:
            prefs = _read_app_preferences(home)
            prefs["background_review"] = {"enabled": True, "run_id": run_id, "project": str(project),
                                          "agent": args.agent, "started_at": state["started_at"]}
            _write_app_preferences(home, prefs)
        return state
    if not state_path.is_file():
        raise ValueError(f"run not found: {run_id}")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    pid = int(state.get("pid") or 0)
    alive = False
    if pid > 0:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False
    if args.run_action == "cancel" and alive:
        try:
            expected_group = int(state.get("process_group") or pid)
            if pid == expected_group and os.getpgid(pid) == expected_group:
                os.killpg(int(state.get("process_group") or pid), 15)
                state["status"] = "cancelled"
            else:
                raise ValueError("run process identity changed; not cancelling")
        except ProcessLookupError:
            alive = False
    elif not alive and state.get("status") == "running":
        state["status"] = "completed"
        state["finished_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    state["output"] = Path(state["log"]).read_text(encoding="utf-8", errors="replace")[-32000:] if state.get("log") else ""
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def _move_to_trash(path: Path, home: Path, dry: bool, *, installed_metadata: bool = False, purge_records: bool = False) -> str:
    if not path.exists() and not path.is_symlink(): return f"missing: {path}"
    if dry: return f"would move to Trash: {path}"
    helper = _source_root() / "scripts" / "trash_existing.py"
    if not helper.is_file():
        marker = home / ".trace" / "skills_source.txt"
        try:
            helper = Path(marker.read_text(encoding="utf-8").strip()).expanduser() / "scripts" / "trash_existing.py"
        except OSError:
            pass
    command = [sys.executable, str(helper), str(path)]
    if installed_metadata: command.append("--installed-metadata")
    if purge_records: command.append("--purge-records")
    subprocess.run(command, check=True,
                   env=dict(os.environ, HOME=str(home)), stdout=subprocess.DEVNULL)
    return f"moved to Trash: {path}"


def _global_hook_config(host: str, home: Path) -> Path:
    return {"codex": home / ".codex" / "hooks.json", "cursor": home / ".cursor" / "hooks.json",
            "claude": home / ".claude" / "settings.json"}[host]


HOOK_EVENTS = {
    "codex": ("SessionStart", "Stop", "SessionEnd"), "claude": ("SessionStart", "Stop", "SessionEnd"),
    "cursor": ("sessionStart", "sessionEnd"), "gemini": ("SessionStart", "SessionEnd"),
    "antigravity": ("SessionStart", "Stop"), "copilot": ("sessionStart", "sessionEnd"),
    "devin": ("pre_user_prompt", "post_cascade_response"), "cline": ("TaskStart", "TaskComplete"),
    "amp": ("session.start", "agent.end"), "opencode": ("session.created", "session.execution.succeeded"),
    "goose": ("SessionStart", "SessionEnd"), "kiro": ("SessionStart", "AgentStop"),
    "junie": ("SessionStart", "SessionEnd"), "factory": ("SessionStart", "SessionEnd"),
}

HOOK_PATHS = {
    "codex": ".codex/hooks.json", "claude": ".claude/settings.json", "cursor": ".cursor/hooks.json",
    "gemini": ".gemini/settings.json", "antigravity": ".gemini/config/hooks.json",
    "copilot": ".copilot/hooks/trace.json", "devin": ".codeium/windsurf/hooks.json",
    "cline": ".cline/hooks/TaskStart", "amp": ".config/amp/plugins/trace.ts",
    "opencode": ".config/opencode/plugins/trace.js", "goose": ".agents/plugins/trace/hooks/hooks.json",
    "kiro": ".kiro/hooks/trace.json", "junie": ".junie/config.json", "factory": ".factory/hooks.json",
}
for _host, _events in HOOK_EVENTS.items():
    HOSTS[_host].update(hook_path=HOOK_PATHS[_host], hook_events=_events)


def _host_hook_path(host: str, home: Path) -> Path:
    return home / HOSTS[host]["hook_path"]


def host_hooks_configured(host: str, home: Path) -> bool:
    path = _host_hook_path(host, home)
    try: return path.is_file() and "trace-hook" in path.read_text(encoding="utf-8")
    except OSError: return False


def _project_installer_module():
    import importlib
    candidates = [_source_root()]
    try:  # a project-local copy records the source checkout it was installed from
        from shared.install_manifest import NAME as _MANIFEST
    except ImportError:
        _MANIFEST = None
    if _MANIFEST:
        try: candidates.append(Path(json.loads((Path(__file__).resolve().parent / _MANIFEST).read_text(encoding="utf-8"))["source"]))
        except (OSError, ValueError, KeyError): pass
    marker = Path.home() / ".trace" / "skills_source.txt"
    if marker.is_file():
        try: candidates.insert(0, Path(marker.read_text(encoding="utf-8").strip()).expanduser())
        except OSError: pass
    for candidate in candidates:
        installer = candidate / "scripts" / "install_project.py"
        if installer.is_file():
            sys.path.insert(0, str(candidate / "runtime"))
            sys.path.insert(0, str(candidate / "scripts"))
            return importlib.import_module("install_project")
    raise RuntimeError("Trace project hook adapter source is unavailable")


def _global_hook_shim(home: Path) -> Path:
    return home / ".trace" / "bin" / "trace-hook"


def _install_global_hooks(host: str, home: Path) -> None:
    source = _source_root()
    hook_dir = home / ".trace" / "hooks"
    hook_dir.mkdir(parents=True, exist_ok=True)
    for name in ("enqueue.py", "cue_context.py", "resolve_shared.py"):
        shutil.copy2(source / "integrations" / "hooks" / name, hook_dir / name)
    shim = _global_hook_shim(home)
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text(
        "#!/usr/bin/env python3\nimport argparse, subprocess, sys\nfrom pathlib import Path\n"
        "p=argparse.ArgumentParser(); p.add_argument('--host',required=True); p.add_argument('--event',required=True); a=p.parse_args()\n"
        "base=Path(__file__).resolve().parent.parent/'hooks'\n"
        "starts={'SessionStart','sessionStart','TaskStart','session.start','session.created','pre_user_prompt'}\n"
        "script='cue_context.py' if a.event in starts else 'enqueue.py'\n"
        "args=[sys.executable,str(base/script),'--host',a.host]\n"
        "if script=='enqueue.py': args += ['--event',a.event]\n"
        "raise SystemExit(subprocess.call(args))\n", encoding="utf-8")
    shim.chmod(0o755)
    command = f"python3 {shlex.quote(str(shim))}"
    start_command = f"{command} --event SessionStart"
    project_installer = _project_installer_module()
    config = _global_hook_config(host, home)
    data = project_installer._load_json(config)
    if host == "cursor":
        updated = project_installer._cursor_hooks(data, command, start_command)
    else:
        updated = project_installer._claude_or_codex_hooks(data, command, start_command, host=host)
    project_installer._atomic_write(config, json.dumps(updated, indent=2) + "\n")


def _install_host_hooks(host: str, home: Path) -> None:
    if host in {"codex", "cursor", "claude"}:
        _install_global_hooks(host, home)
        return
    source = _source_root()
    hook_dir = home / ".trace" / "hooks"
    hook_dir.mkdir(parents=True, exist_ok=True)
    for name in ("enqueue.py", "cue_context.py", "resolve_shared.py"):
        shutil.copy2(source / "integrations" / "hooks" / name, hook_dir / name)
    shim = _global_hook_shim(home)
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text("#!/usr/bin/env python3\nimport argparse, subprocess, sys\nfrom pathlib import Path\n"
                    "p=argparse.ArgumentParser(); p.add_argument('--host',required=True); p.add_argument('--event',required=True); a=p.parse_args()\n"
                    "base=Path(__file__).resolve().parent.parent/'hooks'\n"
                    "start=a.event.lower() in {'sessionstart','session.start','session.created','taskstart','pre_user_prompt'}\n"
                    "script='cue_context.py' if start else 'enqueue.py'\n"
                    "args=[sys.executable,str(base/script),'--host',a.host]\n"
                    "if script=='enqueue.py': args += ['--event',a.event]\n"
                    "raise SystemExit(subprocess.call(args))\n", encoding="utf-8")
    shim.chmod(0o755)
    command = f"python3 {shlex.quote(str(shim))}"
    config = _host_hook_path(host, home)
    config.parent.mkdir(parents=True, exist_ok=True)
    events = HOSTS[host]["hook_events"]
    if host == "factory":
        project_installer = _project_installer_module()
        data = project_installer._load_json(config)
        updated = project_installer._claude_or_codex_hooks(data, command, f"{command} --event SessionStart", host=host)
        project_installer._atomic_write(config, json.dumps(updated, indent=2) + "\n")
        return
    if host == "copilot":
        try: data = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        except (OSError, ValueError): data = {}
        hooks = data.setdefault("hooks", {})
        for event in events:
            rows = hooks.setdefault(event, [])
            if not any("trace-hook" in json.dumps(row) for row in rows):
                rows.append({"type": "command", "command": f"{command} --host {host} --event {event}"})
        data["version"] = 1
        config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif host == "kiro":
        hooks = [{"name": f"Trace {event}", "trigger": event,
                  "action": {"type": "command", "command": f"{command} --host {host} --event {event}"}}
                 for event in events]
        config.write_text(json.dumps({"version": "v1", "hooks": hooks}, indent=2) + "\n", encoding="utf-8")
    elif host in {"gemini", "antigravity", "devin", "factory"}:
        try: data = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        except (OSError, ValueError): data = {}
        hooks = data.setdefault("hooks", {})
        for event in events:
            rows = hooks.setdefault(event, [])
            if not any("trace-hook" in json.dumps(row) for row in rows):
                rows.append({"matcher": event, "hooks": [{"name": "trace", "type": "command", "command": f"{command} --host {host} --event {event}"}]})
        config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif host == "goose":
        plugin_root = config.parents[1]
        plugin_root.mkdir(parents=True, exist_ok=True)
        (plugin_root / "plugin.json").write_text(json.dumps({"name": "trace", "version": "1.0.0", "description": "Trace session lifecycle hooks"}, indent=2) + "\n", encoding="utf-8")
        hooks = {event: [{"hooks": [{"type": "command", "command": f"{command} --host {host} --event {event}"}]}] for event in events}
        config.write_text(json.dumps({"hooks": hooks}, indent=2) + "\n", encoding="utf-8")
    elif host == "cline":
        for event in events:
            path = config.parent / event
            path.write_text(f"#!/bin/sh\nexec {command} --host {host} --event {event}\n", encoding="utf-8")
            path.chmod(0o755)
    elif host == "amp":
        config.write_text("import { spawnSync } from 'node:child_process';\n"
                          "const call = (name, payload) => spawnSync('python3', [" + json.dumps(str(shim)) + ", '--host', 'amp', '--event', name], {input: JSON.stringify(payload), encoding: 'utf8'});\n"
                          "export default function (amp) {\n"
                          "  amp.on('session.start', (event) => call('session.start', event));\n"
                          "  amp.on('agent.end', (event) => call('agent.end', event));\n"
                          "}\n", encoding="utf-8")
    elif host == "opencode":
        config.write_text("import { Plugin } from '@opencode/plugin';\n"
                          "import { spawnSync } from 'node:child_process';\n"
                          "const call = (event) => spawnSync('python3', [" + json.dumps(str(shim)) + ", '--host', 'opencode', '--event', event.type], {input: JSON.stringify(event), encoding: 'utf8'});\n"
                          "export default Plugin.define({ id: 'trace.lifecycle', async setup(ctx) {\n"
                          "  const controller = new AbortController();\n"
                          "  void (async () => { for await (const event of ctx.event.subscribe({types:['session.created','session.execution.succeeded','session.execution.failed','session.execution.interrupted'], signal:controller.signal})) call(event); })();\n"
                          "  return () => controller.abort();\n"
                          "}});\n", encoding="utf-8")
    elif host == "junie":
        try: data = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        except (OSError, ValueError): data = {}
        hooks = data.setdefault("hooks", {})
        for event in events:
            hooks[event] = [*hooks.get(event, []), {"command": f"{command} --host {host} --event {event}", "_trace": True}]
        config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _remove_global_hooks(host: str, home: Path) -> None:
    if host not in {"codex", "cursor", "claude"}:
        path = _host_hook_path(host, home)
        if host == "goose" and path.exists():
            _move_to_trash(path.parents[1], home, False)
            return
        if path.is_file() and host not in {"amp", "opencode", "cline"}:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                def clean(value):
                    if isinstance(value, list): return [item for item in value if "trace-hook" not in json.dumps(item) and not (isinstance(item, dict) and item.get("_trace"))]
                    if isinstance(value, dict): return {k: clean(v) for k, v in value.items()}
                    return value
                path.write_text(json.dumps(clean(data), indent=2) + "\n", encoding="utf-8")
            except (OSError, ValueError): pass
        if host in {"amp", "opencode"} and path.exists(): _move_to_trash(path, home, False)
        if host == "cline":
            for event in HOOK_EVENTS[host]:
                target = path.parent / event
                if target.is_file() and "trace-hook" in target.read_text(encoding="utf-8", errors="ignore"):
                    _move_to_trash(target, home, False)
        return
    config = _global_hook_config(host, home)
    if config.is_file():
        project_installer = _project_installer_module()
        data = project_installer._strip_commands(project_installer._load_json(config))
        hooks = data.get("hooks") or {}
        project_installer._atomic_write(config, json.dumps(data, indent=2) + "\n")


def _emit(name: str, data: dict, as_json: bool) -> None:
    result = {"contract": f"trace.cli/{name}", "contract_version": CONTRACT_VERSION, **data}
    print(json.dumps(result, indent=2, ensure_ascii=False) if as_json else f"tracectl {name}: {result.get('status', 'ready')}")


def _doctor_state(home: Path, detected: dict) -> dict:
    cli = home / ".local" / "bin" / "tracectl"
    roots = [home / relative for host in HOSTS for relative in _skills_roots(host)]
    helper = next((root / "trace-shared" / "scripts" / "full_pass.py" for root in roots
                   if (root / "trace-shared" / "scripts" / "full_pass.py").is_file()), None)
    python = shutil.which("python3")
    current = bool(cli.is_file() and helper and python)
    existing = [name for name, row in detected.items() if row["detected"] and not row["disabled"]]
    missing = [f"{name}: {entry}" for name, row in detected.items() for entry in row["missing"]]
    if not cli.is_file(): missing.append("tracectl CLI missing from ~/.local/bin/tracectl")
    if not helper: missing.append("Trace shared helper bundle missing from host skills")
    if not python: missing.append("python3 is not on PATH")
    fixes = [f"tracectl init --host {name}" for name in existing if detected[name]["missing"]]
    if not cli.is_file() or not helper:
        fixes.append("python3 runtime/shared/scripts/tracectl init --host auto")
    advice = ["Harness allow-rule: permit `tracectl` once.",
              "After full-pass, find and record Item / Actions."]
    advice.extend(f"{name} is disabled ({row['disabled_reason']}); use tracectl init --enable-host {name}, then tracectl init --host {name}."
                  for name, row in detected.items() if row["disabled"])
    return {"status": "current" if current and not missing else "incomplete", "ok": current and not missing,
            "hosts": detected, "missing": missing, "fixes": sorted(set(fixes)), "advice": advice,
            "allow_rule": "tracectl", "cli_name": "tracectl", "version": (_shared_root() / "VERSION").read_text().strip(),
            "python3": python, "tracectl_installed": str(cli) if cli.is_file() else None,
            "helpers_scripts_dir": str(helper.parent) if helper else None,
            "local_bin_on_path": any(Path(p).expanduser().resolve() == cli.parent.resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p)}


def _main(argv: list[str] | None = None, *, project_shim: Path | None = None) -> int:
    parser = _ContractArgumentParser(prog="tracectl")
    subs = parser.add_subparsers(dest="command", required=True)
    init = subs.add_parser("init"); init.add_argument("--project", type=Path); init.add_argument("--project-only", action="store_true"); init.add_argument("--host", default="auto"); group = init.add_mutually_exclusive_group(); group.add_argument("--disable-host"); group.add_argument("--enable-host"); init.add_argument("--mode", choices=("local", "standard"), default="standard"); init.add_argument("--skills", help="Comma-separated Trace skills to install (default: all)"); init.add_argument("--dry-run", action="store_true"); init.add_argument("--json", action="store_true")
    status = subs.add_parser("status"); status.add_argument("--project", type=Path); status.add_argument("--json", action="store_true")
    projects = subs.add_parser("projects"); project_subs = projects.add_subparsers(dest="projects_action", required=True)
    project_scan = project_subs.add_parser("scan"); project_scan.add_argument("--json", action="store_true")
    for action in ("dismiss", "restore", "untrack"):
        p = project_subs.add_parser(action); p.add_argument("--path", required=True); p.add_argument("--json", action="store_true")
    doctor = subs.add_parser("doctor"); doctor.add_argument("--json", action="store_true")
    uninstall = subs.add_parser("uninstall"); uninstall.add_argument("--project", type=Path); uninstall.add_argument("--host"); uninstall.add_argument("--dry-run", action="store_true"); uninstall.add_argument("--json", action="store_true"); uninstall.add_argument("--purge-records", action="store_true"); uninstall.add_argument("--yes", action="store_true")
    prefs = subs.add_parser("prefs"); pref_subs = prefs.add_subparsers(dest="prefs_action", required=True)
    pref_get = pref_subs.add_parser("get"); pref_get.add_argument("--project", type=Path, required=True); pref_get.add_argument("--json", action="store_true")
    pref_mode = pref_subs.add_parser("set-mode"); pref_mode.add_argument("--project", type=Path, required=True); pref_mode.add_argument("--mode", choices=("default", "record_only"), required=True); pref_mode.add_argument("--json", action="store_true")
    pref_suppress = pref_subs.add_parser("suppress"); pref_suppress.add_argument("--project", type=Path, required=True); pref_suppress.add_argument("--location", required=True); pref_suppress.add_argument("--what-id"); pref_suppress.add_argument("--name"); pref_suppress.add_argument("--json", action="store_true")
    pref_suppress_item = pref_subs.add_parser("suppress-item"); pref_suppress_item.add_argument("--project", type=Path, required=True); pref_suppress_item.add_argument("--item-id", required=True); pref_suppress_item.add_argument("--location", required=True); pref_suppress_item.add_argument("--kind", required=True); pref_suppress_item.add_argument("--name"); pref_suppress_item.add_argument("--what-id"); pref_suppress_item.add_argument("--member-path", action="append", default=[]); pref_suppress_item.add_argument("--kind-scoped", action="store_true"); pref_suppress_item.add_argument("--json", action="store_true")
    pref_unsuppress = pref_subs.add_parser("unsuppress"); pref_unsuppress.add_argument("--project", type=Path, required=True); pref_unsuppress.add_argument("--location"); pref_unsuppress.add_argument("--what-id"); pref_unsuppress.add_argument("--json", action="store_true")
    pref_keep = pref_subs.add_parser("keep-workload"); pref_keep.add_argument("--project", type=Path, required=True); pref_keep.add_argument("--kind", required=True); pref_keep.add_argument("--json", action="store_true")
    app_get = pref_subs.add_parser("app-get"); app_get.add_argument("--json", action="store_true")
    app_set = pref_subs.add_parser("app-set"); app_set.add_argument("--key", required=True); app_set.add_argument("--value", required=True); app_set.add_argument("--json", action="store_true")
    memory = subs.add_parser("memory"); memory_subs = memory.add_subparsers(dest="memory_action", required=True)
    memory_set = memory_subs.add_parser("set"); memory_set.add_argument("--project", type=Path, required=True); memory_set.add_argument("--item", required=True); memory_set.add_argument("--base-event-id"); memory_set.add_argument("--action"); memory_set.add_argument("--memory"); memory_set.add_argument("--json", action="store_true")
    run = subs.add_parser("run"); run_subs = run.add_subparsers(dest="run_action", required=True)
    run_start = run_subs.add_parser("start"); run_start.add_argument("--project", type=Path, required=True); run_start.add_argument("--agent", required=True); run_start.add_argument("--prompt"); run_start.add_argument("--background", action="store_true"); run_start.add_argument("--json", action="store_true")
    for action in ("status", "cancel"):
        p = run_subs.add_parser(action); p.add_argument("--run-id", required=True); p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    home = Path.home()
    if args.command == "prefs":
        from . import preferences as project_preferences
        if args.prefs_action == "app-get":
            _emit("prefs", {"status": "ready", "project": "", "preferences": _read_app_preferences(home)}, args.json)
            return 0
        if args.prefs_action == "app-set":
            value = json.loads(args.value)
            prefs = _read_app_preferences(home); prefs[args.key] = value; _write_app_preferences(home, prefs)
            _emit("prefs", {"status": "saved", "project": "", "preferences": prefs, "actions": [f"saved {args.key}"]}, args.json)
            return 0
        project = args.project.expanduser().resolve()
        action = args.prefs_action
        if action == "get":
            status, actions = "ready", []
        elif action == "set-mode":
            project_preferences.write_mode(project, args.mode); status, actions = "saved", [f"set mode: {args.mode}"]
            _mirror_project_mode(home, project, args.mode)
        elif action == "suppress":
            project_preferences.suppress(project, location=args.location, what_id=args.what_id, name=args.name); status, actions = "saved", [f"suppressed: {args.location}"]
        elif action == "suppress-item":
            kind = args.kind.strip().lower()
            if args.member_path:
                keys = [{"location": value, "what_id": None, "name": args.name} for value in args.member_path]
            elif args.kind_scoped:
                keys = [{"location": f"category:{kind}", "what_id": args.what_id or args.item_id, "name": args.name}]
            else:
                keys = [{"location": args.location, "what_id": args.what_id or args.item_id, "name": args.name}]
            for key in keys:
                project_preferences.suppress(project, **key)
            status, actions = "saved", [f"suppressed item: {args.item_id}"]
        elif action == "unsuppress":
            project_preferences.unsuppress(project, location=args.location, what_id=args.what_id); status, actions = "saved", ["restored suppression"]
        else:
            project_preferences.keep_workload_kind(project, args.kind); status, actions = "saved", [f"kept workload kind: {args.kind}"]
        _emit("prefs", {"status": status, "project": str(project),
                         "preferences": project_preferences.load_preferences(project), "actions": actions}, args.json)
        return 0
    if args.command == "projects":
        prefs = _read_app_preferences(home)
        path = str(Path(getattr(args, "path", "")).expanduser().resolve()) if getattr(args, "path", None) else None
        dismissed = {str(Path(value).expanduser().resolve()) for value in prefs.get("dismissed_discoveries", [])}
        if args.projects_action == "dismiss": dismissed.add(path)
        elif args.projects_action == "restore": dismissed.discard(path)
        elif args.projects_action == "untrack":
            _unregister_project(home, Path(path))
            prefs["project_roots"] = [value for value in prefs.get("project_roots", [])
                                       if str(Path(value).expanduser().resolve()) != path]
        if args.projects_action != "scan":
            prefs["dismissed_discoveries"] = sorted(dismissed); _write_app_preferences(home, prefs)
        _emit("projects", {"status": "ready", "projects": _projects(home), "discoveries": _discover_projects(home),
                            "dismissed": sorted(dismissed), "actions": [args.projects_action]}, args.json)
        return 0
    if args.command == "memory":
        try:
            result = _set_item_memory(args.project.expanduser().resolve(), args.item, args.action, args.memory, args.base_event_id)
        except (OSError, ValueError) as exc:
            message = str(exc)
            code = "item_not_found" if message.startswith("item not found:") else "invalid_request"
            _contract_error("memory", code, message, as_json=args.json)
            return 2
        _emit("memory", {"status": "saved", **result}, args.json); return 0
    if args.command == "run":
        try:
            result = _run_command(args, home)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            _contract_error("run", "invalid_request", str(exc), as_json=args.json)
            return 2
        _emit("run", result, args.json); return 0
    detected = detect_hosts(home)
    if args.command == "init":
        if args.disable_host or args.enable_host:
            selected = args.disable_host or args.enable_host
            if selected not in HOSTS: parser.error("unknown host")
            path = home / ".trace" / "host-opt-outs.json"
            current = read_host_optouts_only(path)
            if args.disable_host: current.add(selected)
            else: current.discard(selected)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"hosts": sorted(current)}, indent=2) + "\n", encoding="utf-8")
            action = f"disabled {selected}" if args.disable_host else f"enabled {selected}"
            _emit("init", {"status": action, "hosts": detect_hosts(home), "actions": [action]}, args.json); return 0
        hosts = [n for n, row in detected.items() if row["detected"] and not row["disabled"]] if args.host == "auto" else list(HOSTS) if args.host == "all" else [name for name in args.host.split(",") if name]
        if any(n not in HOSTS for n in hosts): parser.error("unknown host")
        selected_skills = [value for value in args.skills.split(",") if value] if args.skills else None
        actions = [] if args.project_only else init_hosts(hosts, home, dry_run=args.dry_run, skills=selected_skills)
        actions.extend(f"skipped {name}: Trace host opt-out is active" for name, row in detected.items()
                       if row["detected"] and row["disabled"] and args.host in {"auto", "all", name})
        if args.project:
            project = args.project.expanduser().resolve()
            if (project / ".trace" / "opt-out").exists(): actions.append(f"skipped opted-out project: {project}")
            elif args.dry_run: actions.append(f"would configure project rules/hooks/state: {project}")
            else:
                actions.extend(_configure_project_rules(project, hosts))
                script = Path(_project_installer_module().__file__)
                completed = subprocess.run([sys.executable, str(script), "--project", str(project), "--host", ",".join(hosts), "--mode", args.mode], check=True, capture_output=args.json, text=args.json)
                if args.json and completed.stdout.strip():
                    actions.append(completed.stdout.strip())
                _register_project(home, project, args.mode)
                actions.append(f"configured project: {project}")
        _emit("init", {"status": "dry-run" if args.dry_run else "installed", "hosts": detected, "actions": actions}, args.json); return 0
    if args.command == "status":
        _emit("status", status_payload(home, args.project.expanduser().resolve() if args.project else None), args.json); return 0
    if args.command == "doctor":
        state = _doctor_state(home, detected)
        if project_shim is not None and (project_shim.parent.parent / "skills" / "trace-shared" / "INSTALL-MANIFEST.json").is_file():
            from .install_manifest import check_manifest
            project_root = project_shim.parents[2]
            manifest_state = check_manifest(project_root / ".trace" / "skills" / "trace-shared",
                                            project_root / ".trace" / "skills" / "trace-shared" / "scripts" / "tracectl",
                                            launcher=project_shim)
            state.update({"status": "current" if manifest_state["status"] == "current" else "stale",
                          "ok": manifest_state["status"] == "current", "project_install": manifest_state,
                          "installs": {"project": manifest_state}})
        _emit("doctor", state, args.json); return 0
    if args.purge_records and not args.yes: parser.error("--purge-records moves Trace records to Trash and requires explicit --yes")
    project_only = bool(args.project and args.host is None)
    hosts = [] if project_only else list(HOSTS) if args.host in (None, "all") else [args.host]
    if any(n not in HOSTS for n in hosts): parser.error("unknown host")
    manifest = home / ".trace" / "install-manifest.json"
    try: installed_hosts = set(json.loads(manifest.read_text(encoding="utf-8")).get("hosts", []))
    except (OSError, ValueError, AttributeError): installed_hosts = set() if project_only else set(hosts)
    remaining_hosts = installed_hosts if project_only else installed_hosts - set(hosts)
    actions = []
    if args.purge_records:
        if args.dry_run:
            actions.extend(_purge_record_actions(home, args.project.expanduser().resolve() if args.project else None, dry=True))
        else:
            actions.extend(_purge_record_actions(home, args.project.expanduser().resolve() if args.project else None, dry=False))
    for host in hosts:
        for relative_rule in HOSTS[host]["rules"]:
            rule_path = home / relative_rule
            if args.dry_run:
                actions.append(f"would remove Trace rule block from {rule_path}")
            else:
                remove_rule(rule_path)
                actions.append(f"removed Trace rule block from {rule_path}")
        if host == "aider" and not args.dry_run:
            config = home / ".aider.conf.yml"
            if config.is_file():
                old = config.read_text(encoding="utf-8")
                kept = "\n".join(line for line in old.splitlines() if not line.strip().startswith("read: ") or ".aider/AGENTS.md" not in line)
                config.write_text((kept + "\n") if kept.strip() else "", encoding="utf-8")
        for root in _skills_roots(host):
            if any(root in _skills_roots(other) for other in remaining_hosts):
                continue
            for skill in (*SKILLS, "trace-shared"): actions.append(_move_to_trash(home / root / skill, home, args.dry_run))
        if HOSTS[host].get("hook"):
            if args.dry_run: actions.append(f"would remove Trace {host} hook registrations from {_host_hook_path(host, home)}")
            else: _remove_global_hooks(host, home)
    if "cursor" in hosts and "cursor" not in remaining_hosts: actions.append(_move_to_trash(home / ".cursor" / "plugins" / "local" / "trace", home, args.dry_run))
    if any(name in hosts for name in ("codex", "claude")) and not any(name in remaining_hosts for name in ("codex", "claude")):
        actions.append(_move_to_trash(home / ".trace-plugins" / "marketplace", home, args.dry_run))
    if not args.dry_run and not project_only and not remaining_hosts:
        cli = home / ".local" / "bin" / "tracectl"
        if cli.is_file() and "trace-helpers" in cli.read_text(encoding="utf-8", errors="ignore"):
            actions.append(_move_to_trash(cli, home, False))
        if manifest.is_file(): actions.append(_move_to_trash(manifest, home, False, installed_metadata=True))
        marker = home / ".trace" / "skills_source.txt"
        if marker.is_file(): actions.append(_move_to_trash(marker, home, False, installed_metadata=True))
    elif not args.dry_run and not project_only and manifest.is_file():
        manifest.write_text(json.dumps({"version": "1.0", "hosts": sorted(remaining_hosts)}, indent=2) + "\n", encoding="utf-8")
    if args.project:
        if args.dry_run: actions.append(f"would remove project Trace wiring: {args.project}")
        else:
            actions.extend(_configure_project_rules(args.project.expanduser().resolve(), hosts, remove=True))
            script = Path(_project_installer_module().__file__)
            if not script.is_file():
                marker = home / ".trace" / "skills_source.txt"
                try:
                    script = Path(marker.read_text(encoding="utf-8").strip()).expanduser() / "scripts" / "install_project.py"
                except OSError:
                    pass
            subprocess.run([sys.executable, str(script), "--project", str(args.project), "--uninstall"], check=True,
                           stdout=subprocess.DEVNULL if args.json else None)
            _unregister_project(home, args.project.expanduser().resolve())
            actions.append(f"removed host references; retained protected .trace state: {args.project}")
    _emit("uninstall", {"status": "dry-run" if args.dry_run else "uninstalled", "actions": actions}, args.json); return 0


def main(argv: list[str] | None = None, *, project_shim: Path | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    command = arguments[0] if arguments else None
    json_requested = "--json" in arguments
    try:
        return _main(arguments, project_shim=project_shim)
    except Exception as exc:
        if command in CLI_CONTRACT_SCHEMAS and json_requested:
            code = "invalid_request" if isinstance(exc, (OSError, ValueError, subprocess.SubprocessError)) else "internal_error"
            _contract_error(command, code, str(exc), as_json=True)
            return 1
        raise
