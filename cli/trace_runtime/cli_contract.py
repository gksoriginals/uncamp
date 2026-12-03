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

from .core import dump_frontmatter
from .install_manifest import LEGACY_SKILLS, SKILLS, bundle_files, obsolete_helper_copies
from .mcp_config import configure as configure_mcp, remove as remove_mcp
from .host_profiles import load_host_profiles

from .contracts import (
    CLI_CONTRACT_SCHEMAS, CLI_ERROR_SCHEMA, CONTRACT_VERSION,
    _ContractArgumentParser, _contract_error,
)

RULE_START = "<!-- trace-rule:start v=2.0 -->"
RULE_END = "<!-- trace-rule:end -->"


def _prompt_text(name: str) -> str:
    package = Path(__file__).resolve().parent
    for path in (package / "agent-rules" / name,
                 package.parent / "agent-rules" / name,
                 package.parent.parent / "agent-rules" / name):
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(f"Trace prompt is missing: {name}")


RULE_TEXT = _prompt_text("project-rule.md")
RULE_BLOCK = f"{RULE_START}\n{RULE_TEXT}\n{RULE_END}"

# Host detection and capability differences are package data, not resource policy.
HOSTS = load_host_profiles()
MCP_HOSTS = {"cursor", "codex", "claude"}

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
        config = next((home / path for path in adapter["dirs"] if (home / path).exists()), None)
        app_roots = tuple(dict.fromkeys((app_root, home / "Applications")))
        apps = [str(root / app) for root in app_roots for app in adapter["apps"]
                if (root / app).exists()]
        removed = name in manifest.get("hosts", []) and not host_has_install(home, name)
        disabled = name in opted_out or removed
        detected = bool(executable or config or apps)
        missing = []
        for relative in adapter["rules"]:
            if detected and not disabled and not has_rule_block(home / relative):
                missing.append(f"Trace rule block missing at {relative}")
        hook_config = _host_hook_path(name, home) if adapter.get("hook") else None
        if detected and not disabled and adapter.get("hook") and not host_hooks_configured(name, home):
            missing.append(f"lifecycle hooks missing at {hook_config or _global_hook_shim(home)}")
        found[name] = {"detected": detected, "executable": executable,
                       "version": _version(executable) if executable else None,
                       "config_dir": str(config) if config else None, "apps": apps,
                       "tier": "disabled" if disabled else adapter["tier"] if detected else "not-detected",
                       "disabled_reason": "user-opt-out" if name in opted_out else "Trace install files were removed by the user" if removed else None,
                       "disabled": disabled, "hook_config": str(hook_config) if hook_config else None,
                       "hooks": ("configured" if hook_config and host_hooks_configured(name, home)
                                 else "missing" if any("lifecycle hooks missing" in item for item in missing)
                                 else "disabled" if disabled else "not-applicable"),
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
    adapter = HOSTS[host]
    if any((home / relative / "trace_runtime").is_dir() for relative in _skills_roots(host)):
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
    return tuple(HOSTS[host].get("project_rules", ()))


def _source_root() -> Path:
    package = Path(__file__).resolve().parent
    candidates: list[Path] = []
    try:
        manifest_path = package / "INSTALL-MANIFEST.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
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
        if ((candidate / "cli/trace_runtime/VERSION").is_file()
                and (candidate / "scripts/install_project.py").is_file()
                and (candidate / "plugins/trace/hooks/enqueue.py").is_file()):
            return candidate.resolve()
    # Preserve helper-only installs: callers already have their own fallback
    # for operations that require the source checkout.
    return Path(__file__).resolve().parents[2]


def _runtime_root(source: Path | None = None) -> Path:
    source = source or _source_root()
    return source / "cli/trace_runtime"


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


_SHARED_HOOK_FILES = (".trace/hooks/enqueue.py", ".trace/hooks/cue_context.py",
                      ".trace/hooks/resolve_shared.py", ".trace/bin/trace-hook")


def _global_owned_files(host: str) -> list[str]:
    """Home-relative files `init --host` writes for one host (from the host profile data)."""
    owned = list(HOSTS[host]["rules"])
    if HOSTS[host].get("hook") and HOSTS[host].get("hook_path"):
        owned.append(HOSTS[host]["hook_path"])
    if host == "cursor":
        owned.append(".cursor/mcp.json")
    elif host == "codex":
        owned.append(".codex/config.toml")
    elif host == "claude":
        owned.append(".claude.json")
    if host == "aider":
        owned.append(".aider.conf.yml")
    return owned


def _record_created(home: Path, hosts: list[str]) -> dict:
    """Which owned files do not exist yet, so uninstall may remove only what init created."""
    created = {host: [rel for rel in _global_owned_files(host) if not (home / rel).exists()] for host in hosts}
    created["_shared"] = [rel for rel in _SHARED_HOOK_FILES if not (home / rel).exists()]
    return created


def _left_empty(path: Path) -> bool:
    """True when a file holds nothing but Trace's removed entries (blank, or empty hook skeleton)."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if not text.strip():
        return True
    def empty(value) -> bool:
        if isinstance(value, dict):
            return all(empty(item) for key, item in value.items() if key != "version")
        return isinstance(value, list) and not value
    try:
        return path.suffix == ".json" and empty(json.loads(text))
    except ValueError:
        return False


def _trash_created(home: Path, relatives: list[str], *, force: bool = False) -> list[str]:
    installer, actions = _project_installer_module(), []
    for relative in relatives:
        path = home / relative
        if path.is_file() and not path.is_symlink() and (force or _left_empty(path)):
            installer._trash_owned(home, relative)
            actions.append(f"moved Trace-created file to Trash: {path}")
    return actions


def _is_trace_skill(folder: Path) -> bool:
    """A skill folder is Trace's only when its SKILL.md names `trace` or a `trace-` skill."""
    try:
        text = (folder / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(r"^name: trace(?:-[a-z-]+)?\s*$", text, re.M) is not None


PLUGIN_ID = "trace@trace-local"
_RENDERED = (".mcp.json", "hooks/hooks.json")


def _render_marketplace(target: Path, home: Path) -> None:
    """Fill the installed plugin's interpreter and runtime paths for this machine."""
    from .runtime_env import runtime_dir, runtime_python
    for relative in _RENDERED:
        path = target / relative
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            text = text.replace("__TRACE_PYTHON__", str(runtime_python(home)))
            text = text.replace("__TRACE_RUNTIME__", str(runtime_dir(home)))
            path.write_text(text, encoding="utf-8")


def claude_plugin_enabled(home: Path) -> bool:
    try:
        data = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool((data.get("enabledPlugins") or {}).get(PLUGIN_ID))


def _claude_cli() -> str | None:
    return os.environ.get("TRACE_CLAUDE_CLI") or shutil.which("claude")


def _uninstall_claude_plugin(home: Path, *, dry_run: bool) -> list[str]:
    claude = _claude_cli()
    if dry_run:
        return [f"would uninstall Claude plugin {PLUGIN_ID}"]
    if not claude:
        return [f"claude CLI not on PATH; run `claude plugin uninstall {PLUGIN_ID} --scope user`"]
    env = dict(os.environ, HOME=str(home))
    subprocess.run([claude, "plugin", "uninstall", PLUGIN_ID, "--scope", "user"], capture_output=True, text=True, env=env)
    subprocess.run([claude, "plugin", "marketplace", "remove", "trace-local"], capture_output=True, text=True, env=env)
    return [f"uninstalled Claude plugin {PLUGIN_ID} and its trace-local marketplace"]


def _install_claude_plugin(home: Path, marketplace: Path, *, dry_run: bool) -> list[str]:
    """Install the one Trace plugin for Claude Code and retire the pre-plugin surfaces."""
    actions = []
    claude = _claude_cli()
    if dry_run:
        return [f"would install Claude plugin {PLUGIN_ID} from {marketplace}"]
    if not claude:
        return ["claude CLI not on PATH; run `claude plugin marketplace add "
                f"{marketplace} --scope user` and `claude plugin install {PLUGIN_ID} --scope user`"]
    env = dict(os.environ, HOME=str(home))
    listed = subprocess.run([claude, "plugin", "marketplace", "list"], capture_output=True, text=True, env=env)
    if "trace-local" not in listed.stdout:
        subprocess.run([claude, "plugin", "marketplace", "add", str(marketplace), "--scope", "user"],
                       check=True, capture_output=True, text=True, env=env)
    else:
        subprocess.run([claude, "plugin", "marketplace", "update", "trace-local"],
                       capture_output=True, text=True, env=env)
    if not claude_plugin_enabled(home):
        subprocess.run([claude, "plugin", "install", PLUGIN_ID, "--scope", "user"],
                       check=True, capture_output=True, text=True, env=env)
    actions.append(f"installed Claude plugin {PLUGIN_ID} (skills, hooks, MCP) from {marketplace}")
    # Pre-plugin Claude surfaces: copied skills, ~/.claude.json MCP entry, settings.json hooks.
    actions.append(remove_mcp("claude", home))
    _remove_global_hooks("claude", home)
    actions.append(f"removed Trace hooks from {home / '.claude' / 'settings.json'}")
    skills_root = home / ".claude" / "skills"
    for name in ("trace_runtime", *SKILLS, *LEGACY_SKILLS):
        folder = skills_root / name
        if folder.exists() and (name == "trace_runtime" or _is_trace_skill(folder)):
            actions.append(_move_to_trash(folder, home, False))
    return actions


def init_hosts(hosts: list[str], home: Path, *, dry_run: bool, skills: list[str] | None = None) -> list[str]:
    source, actions, installed_hosts = _source_root(), [], []
    manifest = home / ".trace" / "install-manifest.json"
    try:
        prior = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        prior = {}
    mcp_hosts = set(prior.get("mcp_hosts", []))
    for host in sorted(set(hosts) & MCP_HOSTS - {"claude"}):
        result = configure_mcp(host, home, dry_run=True)
        if not result.startswith(("would configure ", "Cursor Trace MCP already configured:",
                                  "Codex Trace MCP already configured:", "Claude Trace MCP already configured:")):
            raise RuntimeError(result)
    selected_skills = [LEGACY_SKILLS.get(name, name) for name in (SKILLS if skills is None else skills)]
    unknown_skills = set(selected_skills) - set(SKILLS)
    if unknown_skills:
        raise ValueError("unknown Trace skill(s): " + ", ".join(sorted(unknown_skills)))
    if not dry_run and (source / "scripts/sync_plugins.py").is_file():
        subprocess.run([sys.executable, str(source / "scripts/sync_plugins.py"), "--bundles-only"], check=True)
    created_now = {} if dry_run else _record_created(home, hosts)
    from .runtime_env import install_runtime
    actions.extend(install_runtime(home, _runtime_root(source), dry_run=dry_run))
    for host in hosts:
        try:
            optouts = set(json.loads((home / ".trace" / "host-opt-outs.json").read_text(encoding="utf-8")).get("hosts", []))
        except (OSError, ValueError, AttributeError):
            optouts = set()
        optouts.update(part.strip().lower() for part in os.environ.get("TRACE_DISABLED_HOSTS", "").split(",") if part.strip())
        if host in optouts:
            actions.append(f"skipped {host}: ~/.trace/host-opt-outs.json disables this host"); continue
        installed_hosts.append(host)
        for relative in ([] if host == "claude" else _skills_roots(host)):
            target = home / relative
            if not dry_run:
                for obsolete, unchanged in obsolete_helper_copies(target / "trace_runtime", source / "cli" / "trace_runtime"):
                    if unchanged:
                        actions.append(_move_to_trash(obsolete, home, False))
                    else:
                        actions.append(f"left user-modified obsolete helper in place: {obsolete}")
                for package_file, source_file in bundle_files(source, selected_skills, include_cli_shim=False):
                    destination = target / package_file
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source_file, destination)
            for skill in selected_skills:
                actions.append(f"{'would install' if dry_run else 'installed'} {host} skill {skill} -> {target / skill}")
            for legacy in LEGACY_SKILLS:
                if _is_trace_skill(target / legacy):
                    actions.append(_move_to_trash(target / legacy, home, dry_run))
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
        if host == "claude":
            pass  # the Trace plugin carries Claude's MCP server; see _install_claude_plugin
        elif host in MCP_HOSTS:
            result = configure_mcp(host, home, dry_run=dry_run)
            if not result.startswith(("configured ", "would configure ", "Cursor Trace MCP already configured:",
                                      "Codex Trace MCP already configured:", "Claude Trace MCP already configured:")):
                raise RuntimeError(result)
            actions.append(result)
            if not dry_run and result.startswith("configured "):
                mcp_hosts.add(host)
        else:
            actions.append(f"{host}: Trace MCP registration is not implemented; Item / Actions access is unavailable for this host")
    source_cli = _runtime_root(source) / "scripts" / "tracectl"
    cli_dest = home / ".local" / "bin" / "tracectl"
    if not dry_run:
        cli_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_cli, cli_dest); cli_dest.chmod(0o755)
        marker = home / ".trace" / "skills_source.txt"; marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(source) + "\n", encoding="utf-8")
    actions.append(f"{'would install' if dry_run else 'installed'} CLI -> {cli_dest}")
    if "cursor" in hosts and (source / "build" / "plugins" / "cursor").is_dir():
        source_plugin, target = source / "build" / "plugins" / "cursor", home / ".cursor" / "plugins" / "local" / "trace"
        if not dry_run:
            for item in (".cursor-plugin", "hooks", "rules"):
                src = source_plugin / item
                if src.is_dir(): shutil.copytree(src, target / item, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} Cursor plugin -> {target}")
    if any(name in hosts for name in ("codex", "claude")) and (source / "build" / "plugins" / "marketplaces" / "trace").is_dir():
        source_plugin, target = source / "build" / "plugins" / "marketplaces" / "trace", home / ".trace-plugins" / "marketplace"
        if not dry_run:
            shutil.copytree(source_plugin, target, dirs_exist_ok=True)
            _render_marketplace(target, home)
        actions.append(f"{'would install' if dry_run else 'installed'} plugin marketplace -> {target}")
        if "claude" in hosts and "claude" in installed_hosts:
            actions.extend(_install_claude_plugin(home, target, dry_run=dry_run))
    for host in hosts:
        if host not in installed_hosts:
            continue  # opted out above
        if not HOSTS[host].get("hook"):
            actions.append(f"{host} rule-only tier; next SessionStart compares the prior baseline")
            continue
        if host == "claude":
            actions.append("claude lifecycle hooks come from the Trace plugin")
            continue
        config = _host_hook_path(host, home)
        if dry_run:
            actions.append(f"would register global {host} lifecycle hooks -> {config}")
        else:
            _install_host_hooks(host, home)
            actions.append(f"registered global {host} lifecycle hooks -> {config}")
        if host == "cline": actions.append("enable Hooks in Cline settings to activate the installed lifecycle hooks")
    if not dry_run:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        created = prior.get("created") if isinstance(prior.get("created"), dict) else {}
        for key, relatives in created_now.items():
            if key == "_shared" or key in installed_hosts:
                created[key] = sorted(set(created.get(key, [])) | set(relatives))
        prior.update({"version": "1.0", "hosts": sorted(set(prior.get("hosts", [])) | set(installed_hosts)),
                      "source": str(source), "skill_names": selected_skills, "created": created,
                      "mcp_hosts": sorted(mcp_hosts)})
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


def _project_agents(root: Path | None, prefs: dict | None = None, detected_hosts: set[str] | None = None) -> list[str]:
    if root is None or not root.is_dir():
        return []
    if isinstance(prefs, dict) and isinstance(prefs.get("agents"), list):
        return [str(a) for a in prefs["agents"] if str(a) in HOSTS]
    configured: list[str] = []
    for host in HOSTS:
        if detected_hosts is not None and host not in detected_hosts:
            continue
        for relative in _project_rule_paths(host):
            if relative == "AGENTS.md" and host not in {"codex", "antigravity"}:
                continue
            candidate = root / relative
            try:
                if candidate.is_file() and RULE_START in candidate.read_text(encoding="utf-8", errors="ignore"):
                    configured.append(host)
                    break
            except OSError:
                continue
    return configured


def _projects(home: Path) -> list[dict]:
    path = home / ".trace" / "index.md"
    if not path.is_file(): return []
    try:
        from .project_root import load_index
        entries = load_index(path).get("projects", [])
    except (OSError, ValueError, TypeError):
        return []
    detected = {name for name, row in detect_hosts(home).items() if row.get("detected") and not row.get("disabled")}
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
                     "agents": _project_agents(root, prefs, detected),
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


def _write_project_index(path: Path, projects: list[dict]) -> None:
    body = (
        "Trace project index. Skills maintain this file. The app reads it.\n\n"
        "```json\n" + json.dumps(projects, indent=2, ensure_ascii=False) + "\n```\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_frontmatter({"schema_version": 1, "projects": projects}, body), encoding="utf-8")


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
        _write_project_index(path, index["projects"])


def _register_project(home: Path, root: Path, mode: str, *, index_path: Path | None = None) -> None:
    import hashlib
    from .project_root import default_index_path, upsert_project
    root = root.expanduser().resolve()
    digest = hashlib.sha256(str(root).encode()).hexdigest()[:8]
    memory = root / ".trace" / "memory"
    upsert_project(index_path or default_index_path(home / ".trace"), project_id=f"{root.name}-{digest}",
                   memory_dir=memory, display_name=root.name, roots=[str(root)])
    from .preferences import write_preferences
    current = write_preferences(root, configured=True)
    _mirror_project_mode(home, root, current and _read_project_mode(root))


def _read_project_mode(root: Path) -> str:
    from .preferences import load_preferences
    return load_preferences(root).get("mode", "default")


def configure_project(home: Path, project: Path, hosts: list[str], mode: str = "local",
                      *, index_path: Path | None = None) -> list[str]:
    """Configure one project without installing or changing any global host integration."""
    project = project.expanduser().resolve(strict=True)
    if not project.is_dir():
        raise ValueError(f"project root is not a directory: {project}")
    if mode not in {"local", "standard"}:
        raise ValueError("project mode must be local or standard")
    selected = sorted(set(hosts))
    unknown = set(selected) - set(HOSTS)
    if unknown:
        raise ValueError("unknown host(s): " + ", ".join(sorted(unknown)))
    if (project / ".trace" / "opt-out").exists():
        raise ValueError(f"Trace is opted out for this project: {project}")

    installer = _project_installer_module()
    created_paths, created_dirs = installer._project_install_ownership(project)
    actions = []
    keep_rule_paths = {rel for host in selected for rel in _project_rule_paths(host)}
    for other_host in HOSTS:
        if other_host in selected:
            continue
        for relative in _project_rule_paths(other_host):
            if relative not in keep_rule_paths:
                remove_rule(project / relative)
    actions.extend(_configure_project_rules(project, selected))
    script = Path(installer.__file__)
    completed = subprocess.run(
        [sys.executable, str(script), "--project", str(project), "--host", ",".join(selected),
         "--mode", mode, "--created-paths-json", json.dumps(created_paths),
         "--created-dirs-json", json.dumps(created_dirs)],
        check=True, capture_output=True, text=True,
    )
    if completed.stdout.strip():
        actions.append(completed.stdout.strip())
    from .preferences import write_preferences
    write_preferences(project, agents=selected)
    _register_project(home, project, mode, index_path=index_path)
    actions.append(f"configured project: {project}")
    return actions


def unconfigure_project(home: Path, project: Path, *, index_path: Path | None = None) -> list[str]:
    """Remove Trace wiring and app registration while retaining project records."""
    project = project.expanduser().resolve(strict=True)
    if not project.is_dir():
        raise ValueError(f"project root is not a directory: {project}")
    actions = _configure_project_rules(project, list(HOSTS), remove=True)
    installer = _project_installer_module()
    subprocess.run([sys.executable, str(Path(installer.__file__)), "--project", str(project), "--uninstall"],
                   check=True, stdout=subprocess.DEVNULL)
    _unregister_project(home, project, index_path=index_path)
    prefs = _read_app_preferences(home)
    prefs["project_roots"] = [value for value in prefs.get("project_roots", [])
                              if str(Path(value).expanduser().resolve()) != str(project)]
    _write_app_preferences(home, prefs)
    actions.append(f"removed Trace wiring; retained project records: {project}")
    return actions


def _unregister_project(home: Path, root: Path, *, index_path: Path | None = None) -> None:
    from .project_root import default_index_path, load_index
    root = root.expanduser().resolve()
    path = index_path or default_index_path(home / ".trace")
    index = load_index(path)
    projects = [row for row in index.get("projects", [])
                if str(root) not in [str(Path(value).expanduser().resolve()) for value in row.get("roots") or []]]
    if len(projects) != len(index.get("projects", [])):
        _write_project_index(path, projects)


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
    activity = []
    for event in events:
        what = event.get("what") or {}
        created = event.get("created") or {}
        agent = event.get("agent") or {}
        project = event.get("project") or {}
        cleanup = event.get("cleanup") if isinstance(event.get("cleanup"), dict) else {}
        proposal = event.get("proposal") if isinstance(event.get("proposal"), dict) else {}
        review = event.get("review") if isinstance(event.get("review"), dict) else {}
        activity.append({
            "event_id": event.get("event_id"), "event_type": event.get("event_type"),
            "status": event.get("status"), "correction_of": event.get("correction_of"),
            "claim": event.get("claim"), "action": event.get("action"), "why": event.get("why"),
            "at": created.get("at"), "path": what.get("location"), "project": str(root),
            "project_id": project.get("id"), "resource_id": what.get("id"),
            "resource_kind": what.get("kind"), "bytes": what.get("bytes"),
            "completeness": what.get("completeness"),
            "runtime_identity": cleanup.get("runtime_identity") or what.get("runtime_identity"),
            "cleanup": {key: cleanup[key] for key in (
                "outcome", "operation_id", "trash_destination", "scope_complete", "reviewed_paths",
                "only_copy_in_trash", "rescued_copy_kept", "runtime_identity") if key in cleanup} or None,
            "proposal": {key: proposal[key] for key in ("action", "reason") if key in proposal} or None,
            "review": {"status": review["status"]} if "status" in review else None,
            "agent_harness": agent.get("harness"),
            "agent_session_id": agent.get("session_id"),
        })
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
    from .insights import compose_insights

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
                "started_at": doc.get("started_at"), "ended_at": doc.get("ended_at"),
                "health": health.get("label"), "back_to_baseline": health.get("passed"),
                "baseline_reliable": health.get("reliability") == "reliable" and health.get("score") is not None,
                "stopped": len(doc.get("stopped", [])), "kept": len(doc.get("kept", [])),
                "disk_reclaimed": None,
                "host_tokens": tokens.get("host"), "trace_tokens": tokens.get("trace"),
                "open": not bool(doc.get("ended_at")), "late_close": bool(doc.get("late_close"))})
    sessions.sort(key=lambda row: row.get("started_at") or "", reverse=True)
    finished = [s for s in sessions if not s["open"] and s["baseline_reliable"]]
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
                       "opt_out": False, "mode": load_preferences(project).get("mode", "default"),
                       "agents": _project_agents(project), "evidence": ["requested"]}
        projects = [matched]
        decisions = len(decisions_rows)
    app_preferences = _read_app_preferences(home)
    activity.sort(key=lambda row: row.get("at") or "", reverse=True)
    project_names = {
        str(Path(row["path"])): (row.get("name") or Path(row["path"]).name)
        for row in projects if row.get("path")
    }
    insights = compose_insights([root for root in roots if root.is_dir()], project_names=project_names)
    outcome_by_session = {
        (row["project_root"], row["session_id"]): row
        for row in insights.get("session_outcomes", [])
    }

    def _apply_insight_fields(row: dict, *, project_key: str) -> None:
        match = outcome_by_session.get((project_key, str(row.get("session_id"))))
        if not match:
            return
        row["outcome"] = match.get("outcome")
        row["impact"] = match.get("impact")
        row["trashed_bytes"] = match.get("trashed_bytes")

    for session in sessions:
        _apply_insight_fields(session, project_key=session["project"])
    for session in detailed_sessions:
        _apply_insight_fields(session, project_key=str(session.get("project_root") or session.get("project") or ""))
    return {"status": "ready", "hosts": detect_hosts(home), "projects": projects, "sessions": (detailed_sessions if project else sessions)[:50],
        "items": items, "decide_later": decisions_rows, "activity": activity[:200],
        "discoveries": _discover_projects(home), "app_preferences": app_preferences,
        "insights": insights,
        "open_sessions": sum(s["open"] for s in sessions), "decide_later_count": decisions,
        "totals": {"back_to_baseline": sum(bool(s["back_to_baseline"]) for s in finished), "sessions": len(finished),
            "processes_stopped": sum(s["stopped"] for s in sessions), "disk_reclaimed": disk_reclaimed,
            "avg_trace_tokens": round(sum((s["trace_tokens"] if isinstance(s["trace_tokens"], int) else (s["trace_tokens"] or {}).get("direct_estimate", 0)) for s in sessions) / len(sessions), 2) if sessions else 0}}


def _set_item_guidance(project: Path, item_id: str, recommendations: list[dict],
                       base_event_id: str | None) -> dict:
    from datetime import datetime, timezone
    from .memory import current_items, default_memory_dir, read_events, write_events_markdown
    events = read_events(default_memory_dir(project))
    row = next((item for item in current_items(events, project_root=project) if item.get("id") == item_id), None)
    if not row:
        raise ValueError(f"item not found: {item_id}")
    if row.get("event_id") != base_event_id:
        raise ValueError("item changed since it was read; reload before editing")
    previous = next((event for event in events if event.get("event_id") == row["event_id"]), None)
    if not previous:
        raise ValueError("current item revision is missing")
    revised = dict(previous)
    revised["event_id"] = "item-edit-" + os.urandom(12).hex()
    revised["correction_of"] = previous["event_id"]
    revised["created"] = {"at": datetime.now(timezone.utc).isoformat(), "source": "observed"}
    revised["schema_version"] = 2
    revised["recommendations"] = recommendations
    revised["agent"] = {**(previous.get("agent") or {}), "harness": "tracectl", "session_id": "app"}
    write_events_markdown(default_memory_dir(project), [revised])
    return {"item": item_id, "event_id": revised["event_id"], "previous_event_id": previous["event_id"]}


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




def _host_hook_path(host: str, home: Path) -> Path:
    return home / HOSTS[host]["hook_path"]


def host_hooks_configured(host: str, home: Path) -> bool:
    if host == "claude":  # Claude's hooks ship in the Trace plugin
        return claude_plugin_enabled(home)
    path = _host_hook_path(host, home)
    try: return path.is_file() and "trace-hook" in path.read_text(encoding="utf-8")
    except OSError: return False


def _project_installer_module():
    import importlib
    candidates = [_source_root()]
    try:  # a project-local copy records the source checkout it was installed from
        from trace_runtime.install_manifest import NAME as _MANIFEST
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
            sys.path.insert(0, str(candidate / "cli"))
            sys.path.insert(0, str(candidate / "scripts"))
            return importlib.import_module("install_project")
    raise RuntimeError("Trace project hook adapter source is unavailable")


def _global_hook_shim(home: Path) -> Path:
    return home / ".trace" / "bin" / "trace-hook"


def _write_hook_shim(home: Path) -> str:
    """Copy the shared hook adapters into ~/.trace/hooks and write the one trace-hook shim."""
    source = _source_root()
    hook_dir = home / ".trace" / "hooks"
    hook_dir.mkdir(parents=True, exist_ok=True)
    for name in ("enqueue.py", "cue_context.py", "resolve_shared.py"):
        shutil.copy2(source / "plugins" / "trace" / "hooks" / name, hook_dir / name)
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
    from .runtime_env import runtime_python
    python = runtime_python(home)
    return f"{shlex.quote(str(python if python.is_file() else sys.executable))} {shlex.quote(str(shim))}"


def _install_host_hooks(host: str, home: Path) -> None:
    command = _write_hook_shim(home)
    if host in {"codex", "cursor", "claude", "factory"}:
        project_installer = _project_installer_module()
        config = _global_hook_config(host, home) if host != "factory" else _host_hook_path(host, home)
        config.parent.mkdir(parents=True, exist_ok=True)
        data = project_installer._load_json(config)
        start_command = f"{command} --event SessionStart"
        if host == "cursor":
            updated = project_installer._cursor_hooks(data, command, start_command)
        else:
            updated = project_installer._claude_or_codex_hooks(data, command, start_command, host=host)
        project_installer._atomic_write(config, json.dumps(updated, indent=2) + "\n")
        return
    config = _host_hook_path(host, home)
    config.parent.mkdir(parents=True, exist_ok=True)
    events = HOSTS[host]["hook_events"]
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
    elif host in {"gemini", "antigravity", "devin"}:
        try: data = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        except (OSError, ValueError): data = {}
        hooks = data.setdefault("hooks", {})
        for event in events:
            rows = hooks.setdefault(event, [])
            if not any("trace-hook" in json.dumps(row) for row in rows):
                entry = {"hooks": [{"name": "trace", "type": "command", "command": f"{command} --host {host} --event {event}"}]}
                matcher = HOSTS[host].get("hook_matchers", {}).get(event, event)
                if matcher is not None:
                    entry["matcher"] = matcher
                rows.append(entry)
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
                          "const call = (name, payload) => spawnSync(" + json.dumps(sys.executable) + ", [" + json.dumps(str(_global_hook_shim(home))) + ", '--host', 'amp', '--event', name], {input: JSON.stringify(payload), encoding: 'utf8'});\n"
                          "export default function (amp) {\n"
                          "  amp.on('session.start', (event) => call('session.start', event));\n"
                          "  amp.on('agent.end', (event) => call('agent.end', event));\n"
                          "}\n", encoding="utf-8")
    elif host == "opencode":
        config.write_text("import { Plugin } from '@opencode/plugin';\n"
                          "import { spawnSync } from 'node:child_process';\n"
                          "const call = (event) => spawnSync(" + json.dumps(sys.executable) + ", [" + json.dumps(str(_global_hook_shim(home))) + ", '--host', 'opencode', '--event', event.type], {input: JSON.stringify(event), encoding: 'utf8'});\n"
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
            for event in HOSTS[host]["hook_events"]:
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
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False)); return
    print(f"tracectl {name}: {result.get('status', 'ready')}")
    for label in ("missing", "fixes"):
        for line in result.get(label) or []:
            print(f"  {label[:-1] if label == 'fixes' else label}: {line}")


def _doctor_state(home: Path, detected: dict) -> dict:
    cli = home / ".local" / "bin" / "tracectl"
    roots = [home / relative for host in HOSTS for relative in _skills_roots(host)]
    runtime = next((root / "trace_runtime" for root in roots
                    if (root / "trace_runtime" / "mcp_server.py").is_file()), None)
    python = shutil.which("python3")
    current = bool(cli.is_file() and runtime and python)
    existing = [name for name, row in detected.items() if row["detected"] and not row["disabled"]]
    missing = [f"{name}: {entry}" for name, row in detected.items() for entry in row["missing"]]
    if not cli.is_file(): missing.append("tracectl CLI missing from ~/.local/bin/tracectl")
    if not runtime: missing.append("Trace shared runtime bundle missing from host skills")
    if not python: missing.append("python3 is not on PATH")
    fixes = [f"tracectl init --host {name}" for name in existing if detected[name]["missing"]]
    if not cli.is_file() or not runtime:
        fixes.append("python3 cli/trace_runtime/scripts/tracectl init --host auto")
    advice = ["Harness allow-rule: permit `tracectl` once."]
    advice.extend(f"{name} is disabled ({row['disabled_reason']}); use tracectl init --enable-host {name}, then tracectl init --host {name}."
                  for name, row in detected.items() if row["disabled"])
    return {"status": "current" if current and not missing else "incomplete", "ok": current and not missing,
            "hosts": detected, "missing": missing, "fixes": sorted(set(fixes)), "advice": advice,
            "allow_rule": "tracectl", "cli_name": "tracectl", "version": (_runtime_root() / "VERSION").read_text().strip(),
            "python3": python, "tracectl_installed": str(cli) if cli.is_file() else None,
            "runtime_dir": str(runtime) if runtime else None,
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
    prefs = subs.add_parser("prefs", description="Per-project behavior: default requires explicit user approval for the exact removal after safety checks; record_only previews complete, explicitly user-directed pre-existing changes without disk or tool action, while eligible session-owned processes still stop at SessionEnd."); pref_subs = prefs.add_subparsers(dest="prefs_action", required=True)
    pref_get = pref_subs.add_parser("get"); pref_get.add_argument("--project", type=Path, required=True); pref_get.add_argument("--json", action="store_true")
    pref_mode = pref_subs.add_parser("set-mode", description="Set default (explicit user approval required before removal) or record_only (explicitly directed pre-existing changes previewed, no disk/tool retirement; SessionEnd process stops still apply)."); pref_mode.add_argument("--project", type=Path, required=True); pref_mode.add_argument("--mode", choices=("default", "record_only"), required=True); pref_mode.add_argument("--json", action="store_true")
    pref_suppress = pref_subs.add_parser("suppress"); pref_suppress.add_argument("--project", type=Path, required=True); pref_suppress.add_argument("--location", required=True); pref_suppress.add_argument("--what-id"); pref_suppress.add_argument("--name"); pref_suppress.add_argument("--json", action="store_true")
    pref_suppress_item = pref_subs.add_parser("suppress-item"); pref_suppress_item.add_argument("--project", type=Path, required=True); pref_suppress_item.add_argument("--item-id", required=True); pref_suppress_item.add_argument("--location", required=True); pref_suppress_item.add_argument("--name"); pref_suppress_item.add_argument("--json", action="store_true")
    pref_unsuppress = pref_subs.add_parser("unsuppress"); pref_unsuppress.add_argument("--project", type=Path, required=True); pref_unsuppress.add_argument("--location"); pref_unsuppress.add_argument("--what-id"); pref_unsuppress.add_argument("--json", action="store_true")
    pref_keep = pref_subs.add_parser("keep-workload"); pref_keep.add_argument("--project", type=Path, required=True); pref_keep.add_argument("--kind", required=True); pref_keep.add_argument("--json", action="store_true")
    app_get = pref_subs.add_parser("app-get"); app_get.add_argument("--json", action="store_true")
    app_set = pref_subs.add_parser("app-set"); app_set.add_argument("--key", required=True); app_set.add_argument("--value", required=True); app_set.add_argument("--json", action="store_true")
    guidance = subs.add_parser("guidance"); guidance_subs = guidance.add_subparsers(dest="guidance_action", required=True)
    guidance_set = guidance_subs.add_parser("set"); guidance_set.add_argument("--project", type=Path, required=True); guidance_set.add_argument("--item", required=True); guidance_set.add_argument("--base-event-id", required=True); guidance_set.add_argument("--recommendations-json", required=True); guidance_set.add_argument("--json", action="store_true")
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
            project_preferences.suppress(project, location=args.location, what_id=args.item_id, name=args.name)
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
    if args.command == "guidance":
        try:
            recommendations = json.loads(args.recommendations_json)
            if not isinstance(recommendations, list):
                raise ValueError("recommendations-json must be a JSON array")
            result = _set_item_guidance(args.project.expanduser().resolve(), args.item, recommendations, args.base_event_id)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            message = str(exc)
            code = "item_not_found" if message.startswith("item not found:") else "invalid_request"
            _contract_error("guidance", code, message, as_json=args.json)
            return 2
        _emit("guidance", {"status": "saved", **result}, args.json); return 0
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
        try:
            actions = [] if args.project_only else init_hosts(hosts, home, dry_run=args.dry_run, skills=selected_skills)
        except (RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        actions.extend(f"skipped {name}: Trace host opt-out is active" for name, row in detected.items()
                       if row["detected"] and row["disabled"] and args.host in {"auto", "all", name})
        if args.project:
            project = args.project.expanduser().resolve()
            if (project / ".trace" / "opt-out").exists(): actions.append(f"skipped opted-out project: {project}")
            elif args.dry_run: actions.append(f"would configure project rules/hooks/state: {project}")
            else:
                actions.extend(configure_project(home, project, hosts, args.mode))
        _emit("init", {"status": "dry-run" if args.dry_run else "installed", "hosts": detected, "actions": actions}, args.json); return 0
    if args.command == "status":
        _emit("status", status_payload(home, args.project.expanduser().resolve() if args.project else None), args.json); return 0
    if args.command == "doctor":
        state = _doctor_state(home, detected)
        if project_shim is not None and (project_shim.parent.parent / "skills" / "trace_runtime" / "INSTALL-MANIFEST.json").is_file():
            from .install_manifest import check_manifest
            project_root = project_shim.parents[2]
            manifest_state = check_manifest(project_root / ".trace" / "skills" / "trace_runtime",
                                            project_root / ".trace" / "skills" / "trace_runtime" / "scripts" / "tracectl",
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
    try:
        prior_manifest = json.loads(manifest.read_text(encoding="utf-8"))
        installed_hosts = set(prior_manifest.get("hosts", []))
    except (OSError, ValueError, AttributeError):
        prior_manifest, installed_hosts = {}, set() if project_only else set(hosts)
    created = prior_manifest.get("created") if isinstance(prior_manifest.get("created"), dict) else {}
    mcp_hosts = set(prior_manifest.get("mcp_hosts", []))
    remaining_hosts = installed_hosts if project_only else installed_hosts - set(hosts)
    actions = []
    if args.purge_records:
        if args.dry_run:
            actions.extend(_purge_record_actions(home, args.project.expanduser().resolve() if args.project else None, dry=True))
        else:
            actions.extend(_purge_record_actions(home, args.project.expanduser().resolve() if args.project else None, dry=False))
    for host in hosts:
        if host == "claude" and "claude" in installed_hosts:
            actions.extend(_uninstall_claude_plugin(home, dry_run=args.dry_run))
            actions.append(remove_mcp(host, home, dry_run=args.dry_run))
        elif host in mcp_hosts:
            actions.append(remove_mcp(host, home, dry_run=args.dry_run))
        elif host in MCP_HOSTS:
            actions.append(f"{host}: MCP entry was not installed by Trace; left unchanged")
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
            for skill in (*SKILLS, *LEGACY_SKILLS, "trace_runtime"):
                if skill in LEGACY_SKILLS and not _is_trace_skill(home / root / skill): continue
                actions.append(_move_to_trash(home / root / skill, home, args.dry_run))
        if HOSTS[host].get("hook"):
            if args.dry_run: actions.append(f"would remove Trace {host} hook registrations from {_host_hook_path(host, home)}")
            else: _remove_global_hooks(host, home)
        mcp_hosts.discard(host)
    if "cursor" in hosts and "cursor" not in remaining_hosts: actions.append(_move_to_trash(home / ".cursor" / "plugins" / "local" / "trace", home, args.dry_run))
    if any(name in hosts for name in ("codex", "claude")) and not any(name in remaining_hosts for name in ("codex", "claude")):
        actions.append(_move_to_trash(home / ".trace-plugins" / "marketplace", home, args.dry_run))
    if not args.dry_run and not project_only:
        for host in hosts:
            actions.extend(_trash_created(home, created.pop(host, [])))
        if not remaining_hosts:
            actions.extend(_trash_created(home, created.pop("_shared", []), force=True))
    if not args.dry_run and not project_only and not remaining_hosts:
        cli = home / ".local" / "bin" / "tracectl"
        if cli.is_file() and "trace-helpers" in cli.read_text(encoding="utf-8", errors="ignore"):
            actions.append(_move_to_trash(cli, home, False))
        if manifest.is_file(): actions.append(_move_to_trash(manifest, home, False, installed_metadata=True))
        marker = home / ".trace" / "skills_source.txt"
        if marker.is_file(): actions.append(_move_to_trash(marker, home, False, installed_metadata=True))
        from .runtime_env import runtime_dir
        if runtime_dir(home).is_dir(): actions.append(_move_to_trash(runtime_dir(home), home, False, installed_metadata=True))
    elif not args.dry_run and not project_only and manifest.is_file():
        prior_manifest.update({"version": "1.0", "hosts": sorted(remaining_hosts), "created": created,
                               "mcp_hosts": sorted(mcp_hosts)})
        manifest.write_text(json.dumps(prior_manifest, indent=2) + "\n", encoding="utf-8")
    if args.project:
        if args.dry_run: actions.append(f"would remove project Trace wiring: {args.project}")
        else:
            actions.extend(unconfigure_project(home, args.project))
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
