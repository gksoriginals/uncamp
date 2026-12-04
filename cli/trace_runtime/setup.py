"""Versioned machine-readable CLI and data-driven host onboarding."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .core import atomic_write_text, dump_frontmatter, exclusive_lock
from .install_manifest import LEGACY_SKILLS, SKILLS, bundle_files, obsolete_helper_copies
from .mcp_config import configure as configure_mcp, remove as remove_mcp
from .host_profiles import load_host_profiles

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
        found[name] = {"detected": detected, "executable": executable,
                       "version": _version(executable) if executable else None,
                       "config_dir": str(config) if config else None, "apps": apps,
                       "tier": "disabled" if disabled else adapter["tier"] if detected else "not-detected",
                       "disabled_reason": "user-opt-out" if name in opted_out else "Trace install files were removed by the user" if removed else None,
                       "disabled": disabled, "missing": missing,
                       "fix": f"python3 scripts/setup.py install --host {name}" if missing or removed else None}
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
    return host == "claude" and claude_plugin_enabled(home)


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
                and (candidate / "plugins/trace/trace-install.json").is_file()):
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


def _global_owned_files(host: str) -> list[str]:
    """Home-relative files `init --host` writes for one host (from the host profile data)."""
    owned = list(HOSTS[host]["rules"])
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
_RENDERED = (".mcp.json",)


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
    if claude_plugin_enabled(home):
        subprocess.run([claude, "plugin", "update", PLUGIN_ID, "--scope", "user"],
                       check=True, capture_output=True, text=True, env=env)
    else:
        subprocess.run([claude, "plugin", "install", PLUGIN_ID, "--scope", "user"],
                       check=True, capture_output=True, text=True, env=env)
    actions.append(f"installed Claude plugin {PLUGIN_ID} (skills and MCP) from {marketplace}")
    # Pre-plugin Claude surfaces: copied skills, ~/.claude.json MCP entry, settings.json hooks.
    actions.append(remove_mcp("claude", home))
    skills_root = home / ".claude" / "skills"
    for name in ("trace_runtime", *SKILLS, *LEGACY_SKILLS):
        folder = skills_root / name
        if folder.exists() and (name == "trace_runtime" or _is_trace_skill(folder)):
            actions.append(_move_to_trash(folder, home, False))
    return actions


LEGACY_HOOK_RUNTIME = (".trace/bin/trace-hook", ".trace/hooks")


def _retire_legacy_hook_runtime(home: Path, *, dry_run: bool) -> list[str]:
    from .legacy_hooks import remaining_registrations

    remaining = remaining_registrations(home)
    if remaining:
        return ["legacy hook runtime left in place; remaining: " + "; ".join(remaining)]
    return [_move_to_trash(home / relative, home, dry_run, legacy_hook_runtime=True) for relative in LEGACY_HOOK_RUNTIME
            if (home / relative).exists() or (home / relative).is_symlink()]


def _refresh_codex_plugin(home: Path, *, dry_run: bool) -> list[str]:
    config = home / ".codex" / "config.toml"
    try:
        text = config.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    if not re.search(r'^\s*\[plugins\."trace@trace-local"\]\s*(?:#.*)?$', text, re.MULTILINE):
        return []
    if dry_run:
        return ["would refresh Codex plugin trace@trace-local"]
    codex = os.environ.get("TRACE_CODEX_CLI") or shutil.which("codex")
    if not codex:
        return ["codex CLI not on PATH; run `codex plugin add trace@trace-local`"]
    try:
        result = subprocess.run([codex, "plugin", "add", "trace@trace-local"],
                                env=dict(os.environ, HOME=str(home)), capture_output=True,
                                text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return ["Codex plugin refresh timed out"]
    except OSError as exc:
        return [f"Codex plugin refresh failed: {exc}"]
    if result.returncode:
        return [f"Codex plugin refresh failed ({result.returncode}): {result.stderr.strip()[-500:]}"]
    return ["refreshed Codex plugin trace@trace-local"]


def install(hosts: list[str], home: Path, *, dry_run: bool, skills: list[str] | None = None, app_locations=None) -> list[str]:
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
        actions.extend(_remove_global_hooks(host, home, dry_run=dry_run))
        for relative in ([] if host == "claude" else _skills_roots(host)):
            target = home / relative
            if not dry_run:
                for obsolete, unchanged in obsolete_helper_copies(target / "trace_runtime", source / "cli" / "trace_runtime"):
                    if unchanged:
                        actions.append(_move_to_trash(obsolete, home, False))
                    else:
                        actions.append(f"left user-modified obsolete helper in place: {obsolete}")
                for package_file, source_file in bundle_files(source, selected_skills):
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
    if "cursor" in hosts and (source / "build" / "plugins" / "cursor").is_dir():
        source_plugin, target = source / "build" / "plugins" / "cursor", home / ".cursor" / "plugins" / "local" / "trace"
        if not dry_run:
            actions.extend(_retire_legacy_plugin_hooks(target, home))
            for item in (".cursor-plugin", "rules", "skills"):
                src = source_plugin / item
                if src.is_dir(): shutil.copytree(src, target / item, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} Cursor plugin -> {target}")
    if any(name in hosts for name in ("codex", "claude")) and (source / "build" / "plugins" / "marketplaces" / "trace").is_dir():
        source_plugin, target = source / "build" / "plugins" / "marketplaces" / "trace", home / ".trace-plugins" / "marketplace"
        if not dry_run:
            actions.extend(_retire_legacy_plugin_hooks(target, home))
            shutil.copytree(source_plugin, target, dirs_exist_ok=True)
            _render_marketplace(target, home)
        actions.append(f"{'would install' if dry_run else 'installed'} plugin marketplace -> {target}")
        if "claude" in hosts and "claude" in installed_hosts:
            actions.extend(_install_claude_plugin(home, target, dry_run=dry_run))
        if "codex" in installed_hosts:
            actions.extend(_refresh_codex_plugin(home, dry_run=dry_run))
    actions.extend(_retire_legacy_hook_runtime(home, dry_run=dry_run))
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
    actions.extend(_legacy_cleanup(home, dry_run=dry_run, app_locations=app_locations))
    return actions


def _configure_project_rules(project: Path, hosts: list[str], *, remove: bool = False) -> list[str]:
    actions = []
    for host in hosts:
        relatives = _project_rule_paths(host)
        if host == "codex" and (project / "AGENTS.override.md").is_file():
            relatives = (*relatives, "AGENTS.override.md") if remove else ("AGENTS.override.md",)
        for relative in relatives:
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


def _write_project_index(path: Path, projects: list[dict]) -> None:
    body = (
        "Trace project index. Skills maintain this file.\n\n"
        "```json\n" + json.dumps(projects, indent=2, ensure_ascii=False) + "\n```\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, dump_frontmatter({"schema_version": 1, "projects": projects}, body))


def _mirror_project_mode(home: Path, root: Path, mode: str) -> None:
    """Keep the user's project index mode as a CLI-owned cache of preferences."""
    from .project_root import default_index_path, load_index
    path = default_index_path(home / ".trace")
    target = str(root.expanduser().resolve())
    with exclusive_lock(path):  # the same lock upsert_project holds, so concurrent sessions don't drop rows
        index = load_index(path)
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
    installer = _project_installer_module()
    subprocess.run([sys.executable, str(Path(installer.__file__)), "--project", str(project), "--uninstall"],
                   check=True, stdout=subprocess.DEVNULL)
    actions = _configure_project_rules(project, list(HOSTS), remove=True)
    _unregister_project(home, project, index_path=index_path)
    actions.append(f"removed Trace wiring; retained project records: {project}")
    return actions


def _unregister_project(home: Path, root: Path, *, index_path: Path | None = None) -> None:
    from .project_root import default_index_path, load_index
    root = root.expanduser().resolve()
    path = Path(index_path or default_index_path(home / ".trace"))
    with exclusive_lock(path):  # the same lock upsert_project holds, so concurrent sessions don't drop rows
        index = load_index(path)
        projects = [row for row in index.get("projects", [])
                    if str(root) not in [str(Path(value).expanduser().resolve()) for value in row.get("roots") or []]]
        if len(projects) != len(index.get("projects", [])):
            _write_project_index(path, projects)


def _move_to_trash(path: Path, home: Path, dry: bool, *, installed_metadata: bool = False, purge_records: bool = False, legacy_hook_runtime: bool = False, legacy_app_data: bool = False) -> str:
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
    if legacy_hook_runtime: command.append("--legacy-hook-runtime")
    if legacy_app_data: command.append("--legacy-app-data")
    subprocess.run(command, check=True,
                   env=dict(os.environ, HOME=str(home)), stdout=subprocess.DEVNULL)
    return f"moved to Trash: {path}"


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
    raise RuntimeError("Trace project installer source is unavailable")


def _retire_legacy_plugin_hooks(target: Path, home: Path) -> list[str]:
    # These paths are inside the dedicated Trace plugin installation.
    return [_move_to_trash(path, home, False) for path in (target / "hooks", target / "hooks.json")
            if path.exists()]


def _remove_global_hooks(host: str, home: Path, *, dry_run: bool) -> list[str]:
    from .legacy_hooks import HOST_CONFIGS, HOST_SCRIPTS, TRACE_COMMAND, remove_legacy_hooks

    actions = []
    if relative := HOST_CONFIGS.get(host):
        config = home / relative
        if dry_run:
            actions.append(f"would remove legacy Trace registrations from {config} if present")
        elif backup := remove_legacy_hooks(config):
            actions.append(f"removed legacy Trace registrations from {config}; backup: {backup}")
    for relative in HOST_SCRIPTS.get(host, ()):
        script = home / relative
        if script.is_file() and not script.is_symlink() and TRACE_COMMAND.search(script.read_text()):
            actions.append(_move_to_trash(script, home, dry_run))
    return actions




def uninstall(hosts: list[str], home: Path, *, dry_run: bool, purge_records: bool = False, app_locations=None) -> list[str]:
    manifest = home / ".trace" / "install-manifest.json"
    try:
        prior_manifest = json.loads(manifest.read_text(encoding="utf-8"))
        installed_hosts = set(prior_manifest.get("hosts", []))
    except (OSError, ValueError, AttributeError):
        prior_manifest, installed_hosts = {}, set(hosts)
    created = prior_manifest.get("created") if isinstance(prior_manifest.get("created"), dict) else {}
    mcp_hosts = set(prior_manifest.get("mcp_hosts", []))
    remaining_hosts = installed_hosts - set(hosts)
    actions = []
    if purge_records:
        if dry_run:
            actions.extend(_purge_record_actions(home, None, dry=True))
        else:
            actions.extend(_purge_record_actions(home, None, dry=False))
    for host in hosts:
        actions.extend(_remove_global_hooks(host, home, dry_run=dry_run))
        if host == "claude" and "claude" in installed_hosts:
            actions.extend(_uninstall_claude_plugin(home, dry_run=dry_run))
            actions.append(remove_mcp(host, home, dry_run=dry_run))
        elif host in mcp_hosts:
            actions.append(remove_mcp(host, home, dry_run=dry_run))
        elif host in MCP_HOSTS:
            actions.append(f"{host}: MCP entry was not installed by Trace; left unchanged")
        for relative_rule in HOSTS[host]["rules"]:
            rule_path = home / relative_rule
            if dry_run:
                actions.append(f"would remove Trace rule block from {rule_path}")
            else:
                remove_rule(rule_path)
                actions.append(f"removed Trace rule block from {rule_path}")
        if host == "aider" and not dry_run:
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
                actions.append(_move_to_trash(home / root / skill, home, dry_run))
        mcp_hosts.discard(host)
    if "cursor" in hosts and "cursor" not in remaining_hosts: actions.append(_move_to_trash(home / ".cursor" / "plugins" / "local" / "trace", home, dry_run))
    if any(name in hosts for name in ("codex", "claude")) and not any(name in remaining_hosts for name in ("codex", "claude")):
        actions.append(_move_to_trash(home / ".trace-plugins" / "marketplace", home, dry_run))
    if not dry_run:
        for host in hosts:
            actions.extend(_trash_created(home, created.pop(host, [])))
        if not remaining_hosts:
            actions.extend(_trash_created(home, created.pop("_shared", []), force=True))
    if not dry_run and not remaining_hosts:
        if manifest.is_file(): actions.append(_move_to_trash(manifest, home, False, installed_metadata=True))
        marker = home / ".trace" / "skills_source.txt"
        if marker.is_file(): actions.append(_move_to_trash(marker, home, False, installed_metadata=True))
        from .runtime_env import runtime_dir
        if runtime_dir(home).is_dir(): actions.append(_move_to_trash(runtime_dir(home), home, False, installed_metadata=True))
    elif not dry_run and manifest.is_file():
        prior_manifest.update({"version": "1.0", "hosts": sorted(remaining_hosts), "created": created,
                               "mcp_hosts": sorted(mcp_hosts)})
        manifest.write_text(json.dumps(prior_manifest, indent=2) + "\n", encoding="utf-8")
    actions.extend(_retire_legacy_hook_runtime(home, dry_run=dry_run))
    actions.extend(_legacy_cleanup(home, dry_run=dry_run, app_locations=app_locations))
    return actions


def _legacy_cleanup(home: Path, *, dry_run: bool, app_locations=None) -> list[str]:
    actions = []
    shim = home / ".local/bin/tracectl"
    if shim.is_file() and not shim.is_symlink():
        content = shim.read_text(encoding="utf-8", errors="replace")
        if "trace_runtime" in content or "tracectl" in content and "trace-helpers" in content:
            actions.append(_move_to_trash(shim, home, dry_run))
    for path in (home / "Library/LaunchAgents/local.trace.Trace.plist", home / "Library/Application Support/Trace"):
        if path.exists() and not path.is_symlink():
            actions.append(_move_to_trash(path, home, dry_run, legacy_app_data=True))
    for path in app_locations if app_locations is not None else (Path("/Applications/Trace.app"), home / "Applications/Trace.app"):
        if Path(path).exists():
            actions.append(f"Trace.app found at {path}; drag it to the Trash to remove the old app")
    return actions
