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

CONTRACT_VERSION = "1.0"
RULE_START = "<!-- trace-rule:start v=1.0 -->"
RULE_END = "<!-- trace-rule:end -->"
RULE_TEXT = ("Use Trace's hygienic setup, session-end cleanup and memory writer for project-work resource changes. "
             "Use the project-local tracectl and exact session ID from SessionStart. Read preferences and locked "
             "Item / Actions; respect suppressions and preserve history. Session-owned workloads stop by default "
             "unless kept. Disk Trash requires consent and a fresh identity check. `record_only` forbids removal. "
             "The harness chooses resource discovery and approved actions. Keep Trace inputs in `.trace/tmp`.")
RULE_BLOCK = f"{RULE_START}\n## Trace\n\n{RULE_TEXT}\n{RULE_END}"

# Host detection and capability differences are contracts, not resource policy.
HOSTS = {
    "codex": {"bins": ("codex",), "dirs": (".codex",), "apps": ("Codex.app",), "rule_path": ".codex/AGENTS.md", "tier": "full"},
    "claude": {"bins": ("claude",), "dirs": (".claude",), "apps": ("Claude.app",), "rule_path": ".claude/CLAUDE.md", "tier": "full"},
    "cursor": {"bins": ("cursor-agent", "agent"), "dirs": (".cursor",), "apps": ("Cursor.app",), "rule_path": None, "tier": "full"},
    "antigravity": {"bins": ("agy",), "dirs": (".gemini/config",), "apps": ("Antigravity.app",), "rule_path": ".gemini/GEMINI.md", "tier": "partial"},
    "gemini": {"bins": ("gemini",), "dirs": (".gemini",), "apps": (), "rule_path": ".gemini/GEMINI.md", "tier": "full"},
    "copilot": {"bins": ("copilot",), "dirs": (".copilot",), "apps": ("Visual Studio Code.app",), "rule_path": ".copilot/copilot-instructions.md", "tier": "partial"},
    "devin": {"bins": (), "dirs": (".devin", ".codeium/windsurf"), "apps": ("Windsurf.app", "Devin.app"), "rule_path": ".devin/global_rules.md", "tier": "partial"},
    "cline": {"bins": ("cline",), "dirs": (".cline",), "apps": (), "rule_path": ".agents/AGENTS.md", "tier": "full"},
    "roo": {"bins": (), "dirs": (".roo",), "apps": (), "rule_path": ".roo/rules/trace.md", "tier": "partial"},
    "amp": {"bins": ("amp",), "dirs": (".config/amp",), "apps": (), "rule_path": ".config/agents/AGENTS.md", "tier": "partial"},
    "opencode": {"bins": ("opencode",), "dirs": (".config/opencode",), "apps": (), "rule_path": ".config/opencode/AGENTS.md", "tier": "partial"},
    "aider": {"bins": ("aider",), "dirs": (), "apps": (), "rule_path": ".aider.conf.yml", "tier": "rule-only"},
    "goose": {"bins": ("goose",), "dirs": (".config/goose",), "apps": ("Goose.app",), "rule_path": ".config/goose/AGENTS.md", "tier": "full"},
    "kiro": {"bins": ("kiro-cli",), "dirs": (".kiro",), "apps": ("Kiro.app",), "rule_path": ".kiro/steering/trace.md", "tier": "full"},
    "zed": {"bins": (), "dirs": (".config/zed",), "apps": ("Zed.app",), "rule_path": ".config/zed/AGENTS.md", "tier": "partial"},
    "junie": {"bins": ("junie",), "dirs": (".junie",), "apps": (), "rule_path": ".junie/AGENTS.md", "tier": "partial"},
    "factory": {"bins": ("droid",), "dirs": (".factory",), "apps": (), "rule_path": ".factory/AGENTS.md", "tier": "full"},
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
    opt_out_file = home / ".trace" / "host-opt-outs.json"
    try:
        opted_out = set(json.loads(opt_out_file.read_text(encoding="utf-8")).get("hosts", [])) if opt_out_file.is_file() else set()
    except (OSError, ValueError, AttributeError):
        opted_out = set()
    opted_out.update(part.strip().lower() for part in os.environ.get("TRACE_DISABLED_HOSTS", "").split(",") if part.strip())
    found = {}
    for name, adapter in HOSTS.items():
        executable = next((shutil.which(binary) for binary in adapter["bins"] if shutil.which(binary)), None)
        # The user's current Claude installation is deliberately opted out;
        # do not inspect ~/.claude or its settings during detection.
        config = None if name == "claude" else next((home / path for path in adapter["dirs"] if (home / path).exists()), None)
        apps = [str(app_root / app) for app in adapter["apps"] if (app_root / app).exists()]
        disabled = name in opted_out
        detected = bool(executable or config or apps)
        missing = []
        hook_text = ""
        if detected and not disabled and adapter["rule_path"] and not (home / adapter["rule_path"]).exists():
            missing.append(f"rule block missing at {adapter['rule_path']}")
        hook_config = _global_hook_config(name, home) if name in {"codex", "cursor", "claude"} else None
        if name in {"codex", "cursor"} and detected and not disabled:
            try: hook_text = hook_config.read_text(encoding="utf-8") if hook_config.is_file() else ""
            except OSError: hook_text = ""
            if "trace-hook" not in hook_text:
                missing.append(f"global lifecycle hooks missing at {hook_config}")
        found[name] = {"detected": detected, "executable": executable,
                       "version": _version(executable) if executable and name != "claude" else None,
                       "config_dir": str(config) if config else None, "apps": apps,
                       "tier": adapter["tier"] if detected and not disabled else "disabled" if disabled else "not-detected",
                       "disabled": disabled, "hook_config": str(hook_config) if hook_config else None,
                       "hooks": "configured" if hook_config and "trace-hook" in (hook_text if name in {"codex", "cursor"} else "") else "unverified" if name == "claude" and not disabled else "disabled" if disabled else "not-applicable",
                       "missing": missing,
                       "fix": f"tracectl init --host {name}" if missing else None}
    return found


_BLOCK_RE = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->.*?<!-- trace-rule:end -->", re.S)


def upsert_rule(path: Path) -> None:
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    updated = _BLOCK_RE.sub(lambda _: RULE_BLOCK, old, count=1) if _BLOCK_RE.search(old) else (old.rstrip() + "\n\n" if old.strip() else "") + RULE_BLOCK + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated, encoding="utf-8")


def remove_rule(path: Path) -> None:
    if not path.is_file(): return
    result = _BLOCK_RE.sub("", path.read_text(encoding="utf-8"), count=1)
    path.write_text(result, encoding="utf-8")


def _source_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _shared_root(source: Path | None = None) -> Path:
    source = source or _source_root()
    return source / "shared" if (source / "shared" / "VERSION").is_file() else source / "trace-shared"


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


def init_hosts(hosts: list[str], home: Path, *, dry_run: bool) -> list[str]:
    source, actions = _source_root(), []
    for host in hosts:
        try:
            optouts = set(json.loads((home / ".trace" / "host-opt-outs.json").read_text(encoding="utf-8")).get("hosts", []))
        except (OSError, ValueError, AttributeError):
            optouts = set()
        optouts.update(part.strip().lower() for part in os.environ.get("TRACE_DISABLED_HOSTS", "").split(",") if part.strip())
        if host in optouts:
            actions.append(f"skipped {host}: ~/.trace/host-opt-outs.json disables this host"); continue
        for relative in _skills_roots(host):
            target = home / relative
            for skill in SKILLS:
                if not dry_run:
                    target.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(source / skill, target / skill, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
                actions.append(f"{'would install' if dry_run else 'installed'} {host} skill {skill} -> {target / skill}")
            if not dry_run:
                shutil.copytree(_shared_root(source), target / "trace-shared", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
        relative_rule = HOSTS[host]["rule_path"]
        if relative_rule is None:
            actions.append(f"{host} user rules have no file surface; installed its skill/plugin")
            continue
        path = home / relative_rule
        if host == "aider":
            if not dry_run:
                path.parent.mkdir(parents=True, exist_ok=True)
                current = path.read_text(encoding="utf-8") if path.exists() else ""
                if "read: AGENTS.md" not in current: path.write_text(current.rstrip() + ("\n" if current else "") + "read: AGENTS.md\n", encoding="utf-8")
        elif not dry_run: upsert_rule(path)
        actions.append(f"{'would configure' if dry_run else 'configured'} {host} rule -> {path}")
    source_cli = _shared_root(source) / "scripts" / "tracectl"
    cli_dest = home / ".local" / "bin" / "tracectl"
    if not dry_run:
        cli_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_cli, cli_dest); cli_dest.chmod(0o755)
        marker = home / ".trace" / "skills_source.txt"; marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(source) + "\n", encoding="utf-8")
    actions.append(f"{'would install' if dry_run else 'installed'} CLI -> {cli_dest}")
    if "cursor" in hosts and (source.parent / "plugins" / "cursor").is_dir():
        source_plugin, target = source.parent / "plugins" / "cursor", home / ".cursor" / "plugins" / "local" / "trace"
        if not dry_run:
            for item in (".cursor-plugin", "hooks", "rules"):
                src = source_plugin / item
                if src.is_dir(): shutil.copytree(src, target / item, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} Cursor plugin -> {target}")
    if any(name in hosts for name in ("codex", "claude")) and (source.parent / "plugins" / "marketplaces" / "trace").is_dir():
        source_plugin, target = source.parent / "plugins" / "marketplaces" / "trace", home / ".trace-plugins" / "marketplace"
        if not dry_run: shutil.copytree(source_plugin, target, dirs_exist_ok=True)
        actions.append(f"{'would install' if dry_run else 'installed'} plugin marketplace -> {target}")
    for host in hosts:
        if host not in {"codex", "cursor", "claude"}:
            continue
        if host == "claude" and host in optouts:
            actions.append("skipped claude hooks: host opt-out is active")
            continue
        config = _global_hook_config(host, home)
        if dry_run:
            actions.append(f"would register global {host} lifecycle hooks -> {config}")
        else:
            _install_global_hooks(host, home)
            actions.append(f"registered global {host} lifecycle hooks -> {config}")
    if not dry_run:
        manifest = home / ".trace" / "install-manifest.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        prior = {}
        if manifest.is_file():
            try: prior = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError): prior = {}
        prior.update({"version": "1.0", "hosts": sorted(set(prior.get("hosts", [])) | set(hosts)),
                      "source": str(source), "skill_names": list(SKILLS)})
        manifest.write_text(json.dumps(prior, indent=2) + "\n", encoding="utf-8")
    return actions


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
        rows.append({"id": entry.get("id"), "name": entry.get("display_name"), "path": primary,
                     "exists": Path(primary).is_dir() if primary else False, "opt_out": bool(entry.get("opt_out"))})
    return rows


def status_payload(home: Path, project: Path | None = None) -> dict:
    projects = _projects(home)
    roots = [project] if project else [Path(row["path"]) for row in projects if row["path"] and Path(row["path"]).is_dir()]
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
    for root in roots:
        ledger = root / ".trace" / "trash-ledger.jsonl"
        if ledger.is_file():
            for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
                try:
                    row = json.loads(line)
                    if row.get("kind") == "trash_move" and isinstance(row.get("bytes_moved_to_trash"), int):
                        disk_reclaimed += row["bytes_moved_to_trash"]
                except (ValueError, AttributeError): pass
    return {"status": "ready", "hosts": detect_hosts(home), "projects": projects, "sessions": sessions[:50],
        "open_sessions": sum(s["open"] for s in sessions), "decide_later_count": decisions,
        "totals": {"back_to_baseline": sum(bool(s["back_to_baseline"]) for s in finished), "sessions": len(finished),
            "processes_stopped": sum(s["stopped"] for s in sessions), "disk_reclaimed": disk_reclaimed,
            "avg_trace_tokens": round(sum((s["trace_tokens"] if isinstance(s["trace_tokens"], int) else (s["trace_tokens"] or {}).get("direct_estimate", 0)) for s in sessions) / len(sessions), 2) if sessions else 0}}


def _move_to_trash(path: Path, home: Path, dry: bool, *, installed_metadata: bool = False) -> str:
    if not path.exists() and not path.is_symlink(): return f"missing: {path}"
    if dry: return f"would move to Trash: {path}"
    helper = _source_root() / "trash_existing.py"
    if not helper.is_file():
        marker = home / ".trace" / "skills_source.txt"
        try:
            helper = Path(marker.read_text(encoding="utf-8").strip()).expanduser() / "trash_existing.py"
        except OSError:
            pass
    command = [sys.executable, str(helper), str(path)]
    if installed_metadata: command.append("--installed-metadata")
    subprocess.run(command, check=True,
                   env=dict(os.environ, HOME=str(home)), stdout=subprocess.DEVNULL)
    return f"moved to Trash: {path}"


def _global_hook_config(host: str, home: Path) -> Path:
    return {"codex": home / ".codex" / "hooks.json", "cursor": home / ".cursor" / "hooks.json",
            "claude": home / ".claude" / "settings.json"}[host]


def _project_installer_module():
    import importlib
    candidates = [_source_root()]
    marker = Path.home() / ".trace" / "skills_source.txt"
    if marker.is_file():
        try: candidates.insert(0, Path(marker.read_text(encoding="utf-8").strip()).expanduser())
        except OSError: pass
    for candidate in candidates:
        if (candidate / "install_project.py").is_file():
            sys.path.insert(0, str(candidate))
            return importlib.import_module("install_project")
    raise RuntimeError("Trace project hook adapter source is unavailable")


def _global_hook_shim(home: Path) -> Path:
    return home / ".trace" / "bin" / "trace-hook"


def _install_global_hooks(host: str, home: Path) -> None:
    source = _source_root()
    hook_dir = home / ".trace" / "hooks"
    hook_dir.mkdir(parents=True, exist_ok=True)
    for name in ("enqueue.py", "cue_context.py", "resolve_shared.py"):
        shutil.copy2(source / "hooks" / name, hook_dir / name)
    shim = _global_hook_shim(home)
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text(
        "#!/usr/bin/env python3\nimport argparse, subprocess, sys\nfrom pathlib import Path\n"
        "p=argparse.ArgumentParser(); p.add_argument('--host',required=True); p.add_argument('--event',required=True); a=p.parse_args()\n"
        "base=Path(__file__).resolve().parent.parent/'hooks'\n"
        "starts={'SessionStart','sessionStart','TaskStart','session.start','pre_user_prompt'}\n"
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


def _remove_global_hooks(host: str, home: Path) -> None:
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
    roots = [home / relative for relative in (".agents/skills", ".cursor/skills", ".gemini/antigravity/skills")]
    helper = next((root / "trace-shared" / "scripts" / "full_pass.py" for root in roots
                   if (root / "trace-shared" / "scripts" / "full_pass.py").is_file()), None)
    python = shutil.which("python3")
    current = bool(cli.is_file() and helper and python)
    existing = [name for name, row in detected.items() if row["detected"] and not row["disabled"]]
    missing = [f"{name}: {entry}" for name, row in detected.items() for entry in row["missing"]]
    fixes = [f"tracectl init --host {name}" for name in existing if detected[name]["missing"]]
    if not cli.is_file(): missing.append("tracectl CLI missing from ~/.local/bin/tracectl")
    if not helper: missing.append("Trace shared helper bundle missing from host skills")
    if not python: missing.append("python3 is not on PATH")
    advice = ["Harness allow-rule: permit `tracectl` once.",
              "After full-pass, find and record Item / Actions."]
    return {"status": "current" if current and not missing else "incomplete", "ok": current and not missing,
            "hosts": detected, "missing": missing, "fixes": sorted(set(fixes)), "advice": advice,
            "allow_rule": "tracectl", "cli_name": "tracectl", "version": (_shared_root() / "VERSION").read_text().strip(),
            "python3": python, "tracectl_installed": str(cli) if cli.is_file() else None,
            "helpers_scripts_dir": str(helper.parent) if helper else None,
            "local_bin_on_path": any(Path(p).expanduser().resolve() == cli.parent.resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p)}


def main(argv: list[str] | None = None, *, project_shim: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracectl")
    subs = parser.add_subparsers(dest="command", required=True)
    init = subs.add_parser("init"); init.add_argument("--project", type=Path); init.add_argument("--host", default="auto"); init.add_argument("--mode", choices=("local", "standard"), default="standard"); init.add_argument("--dry-run", action="store_true"); init.add_argument("--json", action="store_true")
    status = subs.add_parser("status"); status.add_argument("--project", type=Path); status.add_argument("--json", action="store_true")
    doctor = subs.add_parser("doctor"); doctor.add_argument("--json", action="store_true")
    uninstall = subs.add_parser("uninstall"); uninstall.add_argument("--project", type=Path); uninstall.add_argument("--host", default="all"); uninstall.add_argument("--dry-run", action="store_true"); uninstall.add_argument("--json", action="store_true"); uninstall.add_argument("--purge-records", action="store_true"); uninstall.add_argument("--confirm-purge-records", action="store_true")
    args = parser.parse_args(argv)
    home = Path.home(); detected = detect_hosts(home)
    if args.command == "init":
        hosts = [n for n, row in detected.items() if row["detected"] and not row["disabled"]] if args.host == "auto" else list(HOSTS) if args.host == "all" else [args.host]
        if any(n not in HOSTS for n in hosts): parser.error("unknown host")
        actions = init_hosts(hosts, home, dry_run=args.dry_run)
        actions.extend(f"skipped {name}: Trace host opt-out is active" for name, row in detected.items()
                       if row["detected"] and row["disabled"] and args.host in {"auto", "all", name})
        if args.project:
            project = args.project.expanduser().resolve()
            if (project / ".trace" / "opt-out").exists(): actions.append(f"skipped opted-out project: {project}")
            elif args.dry_run: actions.append(f"would configure project rules/hooks/state: {project}")
            else:
                script = _source_root() / "install_project.py"
                completed = subprocess.run([sys.executable, str(script), "--project", str(project), "--host", ",".join(hosts), "--mode", args.mode], check=True, capture_output=args.json, text=args.json)
                if args.json and completed.stdout.strip():
                    actions.append(completed.stdout.strip())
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
    if args.purge_records and not args.confirm_purge_records: parser.error("--purge-records requires --confirm-purge-records")
    if args.purge_records: parser.error("record purging is not available yet; project Trace state remains protected")
    hosts = list(HOSTS) if args.host == "all" else [args.host]
    if any(n not in HOSTS for n in hosts): parser.error("unknown host")
    manifest = home / ".trace" / "install-manifest.json"
    try: installed_hosts = set(json.loads(manifest.read_text(encoding="utf-8")).get("hosts", []))
    except (OSError, ValueError, AttributeError): installed_hosts = set(hosts)
    remaining_hosts = installed_hosts - set(hosts)
    actions = []
    for host in hosts:
        relative_rule = HOSTS[host]["rule_path"]
        if relative_rule is None:
            actions.append(f"retained Cursor plugin rule surface for {host}")
        else:
            rule_path = home / relative_rule
            if args.dry_run:
                actions.append(f"would remove Trace rule block from {rule_path}")
            elif host == "aider":
                if rule_path.is_file():
                    old = rule_path.read_text(encoding="utf-8")
                    kept = "\n".join(line for line in old.splitlines() if line.strip() != "read: AGENTS.md")
                    if kept.strip(): rule_path.write_text(kept + "\n", encoding="utf-8")
                    else: actions.append(_move_to_trash(rule_path, home, False))
                actions.append(f"removed Trace Aider directive from {rule_path}")
            else:
                remove_rule(rule_path)
                actions.append(f"removed Trace rule block from {rule_path}")
        for root in _skills_roots(host):
            if any(root in _skills_roots(other) for other in remaining_hosts):
                continue
            for skill in (*SKILLS, "trace-shared"): actions.append(_move_to_trash(home / root / skill, home, args.dry_run))
        if host in {"codex", "cursor", "claude"}:
            if args.dry_run: actions.append(f"would remove Trace {host} hook registrations from {_global_hook_config(host, home)}")
            else: _remove_global_hooks(host, home)
    if "cursor" in hosts and "cursor" not in remaining_hosts: actions.append(_move_to_trash(home / ".cursor" / "plugins" / "local" / "trace", home, args.dry_run))
    if any(name in hosts for name in ("codex", "claude")) and not any(name in remaining_hosts for name in ("codex", "claude")):
        actions.append(_move_to_trash(home / ".trace-plugins" / "marketplace", home, args.dry_run))
    if not args.dry_run and not remaining_hosts:
        cli = home / ".local" / "bin" / "tracectl"
        if cli.is_file() and "trace-helpers" in cli.read_text(encoding="utf-8", errors="ignore"):
            actions.append(_move_to_trash(cli, home, False))
        if manifest.is_file(): actions.append(_move_to_trash(manifest, home, False, installed_metadata=True))
        marker = home / ".trace" / "skills_source.txt"
        if marker.is_file(): actions.append(_move_to_trash(marker, home, False, installed_metadata=True))
    elif not args.dry_run and manifest.is_file():
        manifest.write_text(json.dumps({"version": "1.0", "hosts": sorted(remaining_hosts)}, indent=2) + "\n", encoding="utf-8")
    if args.project:
        if args.dry_run: actions.append(f"would remove project Trace wiring: {args.project}")
        else:
            script = _source_root() / "install_project.py"
            if not script.is_file():
                marker = home / ".trace" / "skills_source.txt"
                try:
                    script = Path(marker.read_text(encoding="utf-8").strip()).expanduser() / "install_project.py"
                except OSError:
                    pass
            subprocess.run([sys.executable, str(script), "--project", str(args.project), "--uninstall"], check=True,
                           stdout=subprocess.DEVNULL if args.json else None)
            actions.append(f"removed host references; retained protected .trace state: {args.project}")
    _emit("uninstall", {"status": "dry-run" if args.dry_run else "uninstalled", "actions": actions}, args.json); return 0
