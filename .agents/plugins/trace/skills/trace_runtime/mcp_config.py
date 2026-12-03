"""Install and remove Trace's required local stdio MCP host registration."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path


LEGACY_SKILLS_ROOTS = {"cursor": ".cursor/skills", "codex": ".agents/skills", "claude": ".claude/skills"}


def _server_command(home: Path) -> dict:
    """The shared runtime's MCP server; see runtime_env.install_runtime."""
    from .runtime_env import runtime_dir, runtime_python
    return {
        "command": str(runtime_python(home)),
        "args": ["-m", "trace_runtime.mcp_server"],
        "env": {"PYTHONPATH": str(runtime_dir(home))},
    }


def _owned_roots(home: Path, host: str) -> set[str]:
    """PYTHONPATH values a Trace-owned entry may carry: the runtime, or a pre-runtime skills copy."""
    from .runtime_env import runtime_dir
    roots = {str(runtime_dir(home))}
    if host in LEGACY_SKILLS_ROOTS:
        roots.add(str(home / LEGACY_SKILLS_ROOTS[host]))
    return roots


def configure(host: str, home: Path, *, dry_run: bool = False) -> str:
    if host == "claude":
        return "Claude gets Trace MCP from the Trace plugin; no ~/.claude.json entry"
    if host not in {"cursor", "codex"}:
        raise ValueError(f"Trace MCP registration is not implemented for {host}")
    command = _server_command(home)
    owned = _owned_roots(home, host)
    if host == "cursor":
        return _configure_json("Cursor", home / ".cursor/mcp.json", command, owned, dry_run)
    return _configure_codex(home / ".codex/config.toml", command, owned, dry_run)


def remove(host: str, home: Path, *, dry_run: bool = False) -> str:
    owned = _owned_roots(home, host)
    if host == "cursor":
        return _remove_json("Cursor", home / ".cursor/mcp.json", owned, dry_run)
    if host == "codex":
        return _remove_codex(home / ".codex/config.toml", owned, dry_run)
    if host == "claude":
        return _remove_json("Claude", home / ".claude.json", owned, dry_run)
    return f"{host}: no Trace MCP registration to remove"


def _owns(server: object, owned: set[str]) -> bool:
    if not isinstance(server, dict):
        return False
    env, args = server.get("env"), server.get("args")
    return (isinstance(env, dict) and env.get("PYTHONPATH") in owned
            and isinstance(args, list) and "trace_runtime.mcp_server" in args)


def _codex_block(command: dict) -> str:
    args = json.dumps(command["args"], ensure_ascii=False)
    env = "{ " + ", ".join(f"{key} = {json.dumps(value, ensure_ascii=False)}"
                            for key, value in command["env"].items()) + " }"
    return ("[mcp_servers.trace]\n"
            f"command = {json.dumps(command['command'])}\n"
            f"args = {args}\n"
            f"env = {env}\n")


def _codex_data(text: str) -> dict:
    return tomllib.loads(text) if text.strip() else {}


def _configure_codex(path: Path, command: dict, owned: set[str], dry_run: bool) -> str:
    try:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        data = _codex_data(text)
    except (OSError, tomllib.TOMLDecodeError):
        return f"Codex config is unreadable TOML; left unchanged: {path}"
    old = (data.get("mcp_servers") or {}).get("trace")
    if old is not None and not _owns(old, owned):
        return f"Codex MCP server name 'trace' is already in use; left unchanged: {path}"
    if (isinstance(old, dict) and all(old.get(key) == value for key, value in command.items())
            and set(old) <= {"command", "args", "env", "startup_timeout_sec"}
            and old.get("startup_timeout_sec", 30) == 30):
        return f"Codex Trace MCP already configured: {path}"
    # Replacing only the Trace-owned section preserves every other TOML entry.
    if old is not None:
        text = _remove_codex_block(text)
    text = text.rstrip() + ("\n\n" if text.strip() else "") + _codex_block(command)
    try:
        _codex_data(text)
    except tomllib.TOMLDecodeError:
        return f"Codex config could not be safely extended; left unchanged: {path}"
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return f"{'would configure' if dry_run else 'configured'} Codex Trace MCP -> {path}"


def _remove_codex_block(text: str) -> str:
    """Drop [mcp_servers.trace] and its subtables such as [mcp_servers.trace.env]."""
    return re.sub(r"(?ms)^\[mcp_servers\.trace(?:\.[^\]]+)?\]\s*.*?(?=^\[|\Z)", "", text).lstrip("\n")


def _remove_codex(path: Path, owned: set[str], dry_run: bool) -> str:
    try:
        text = path.read_text(encoding="utf-8")
        data = _codex_data(text)
    except (OSError, tomllib.TOMLDecodeError):
        return f"Codex Trace MCP config missing or unreadable: {path}"
    old = (data.get("mcp_servers") or {}).get("trace")
    if not _owns(old, owned):
        return f"Codex Trace MCP entry not owned by this install; left unchanged: {path}"
    if not dry_run:
        path.write_text(_remove_codex_block(text), encoding="utf-8")
    return f"{'would remove' if dry_run else 'removed'} Codex Trace MCP entry from {path}"


def _configure_json(label: str, path: Path, command: dict, owned: set[str], dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return f"{label} MCP config is unreadable; left unchanged: {path}"
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        return f"{label} MCP config has an unsupported shape; left unchanged: {path}"
    servers = data.setdefault("mcpServers", {})
    old = servers.get("trace")
    if old is not None and not _owns(old, owned):
        return f"{label} MCP server name 'trace' is already in use; left unchanged: {path}"
    if old == command:
        return f"{label} Trace MCP already configured: {path}"
    servers["trace"] = command
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would configure' if dry_run else 'configured'} {label} Trace MCP -> {path}"


def _remove_json(label: str, path: Path, owned: set[str], dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"{label} Trace MCP config missing or unreadable: {path}"
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or "trace" not in servers:
        return f"no {label} Trace MCP entry in {path}"
    if not _owns(servers.get("trace"), owned):
        return f"{label} Trace MCP entry not owned by this install; left unchanged: {path}"
    if not dry_run:
        del servers["trace"]
        if not servers:
            data.pop("mcpServers", None)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would remove' if dry_run else 'removed'} {label} Trace MCP entry from {path}"
