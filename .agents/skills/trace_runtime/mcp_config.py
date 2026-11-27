"""Install and remove Trace's required local stdio MCP host registration."""
from __future__ import annotations

import json
import re
import shutil
import tomllib
from pathlib import Path


def _server_command(home: Path, host: str) -> dict:
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("Trace MCP requires uv; install uv before installing Trace for this host")
    skills_root = home / ({"cursor": ".cursor/skills", "codex": ".agents/skills",
                           "claude": ".claude/skills"}[host])
    return {
        "command": str(Path(uv).resolve()),
        "args": ["run", "--with", "mcp==2.3.0", "--python", "3.11", "--directory",
                 str(skills_root), "python", "-m", "trace_runtime.mcp_server"],
        # Keep Trace's MCP dependencies out of uv's shared cache. A damaged
        # shared uv cache can prevent the host from starting the MCP server.
        "env": {
            "PYTHONPATH": str(skills_root),
            "UV_CACHE_DIR": str(home / "Library/Caches/Trace/uv"),
            # Avoid probing broken system Python installs before selecting the
            # pinned 3.11 runtime (common on machines with legacy framework Pythons).
            "UV_PYTHON_PREFERENCE": "only-managed",
        },
    }


def configure(host: str, home: Path, *, dry_run: bool = False) -> str:
    if host not in {"cursor", "codex", "claude"}:
        raise ValueError(f"Trace MCP registration is not implemented for {host}")
    command = _server_command(home, host)
    if host == "cursor":
        return _configure_cursor(home / ".cursor/mcp.json", command, dry_run)
    if host == "codex":
        return _configure_codex(home / ".codex/config.toml", command, dry_run)
    return _configure_claude(home / ".claude.json", command, dry_run)


def remove(host: str, home: Path, *, dry_run: bool = False) -> str:
    if host == "cursor":
        skills_root = str(home / ".cursor/skills")
        return _remove_cursor(home / ".cursor/mcp.json", skills_root, dry_run)
    if host == "codex":
        skills_root = str(home / ".agents/skills")
        return _remove_codex(home / ".codex/config.toml", skills_root, dry_run)
    if host == "claude":
        skills_root = str(home / ".claude/skills")
        return _remove_claude(home / ".claude.json", skills_root, dry_run)
    return f"{host}: no Trace MCP registration to remove"


def _owns(server: object, skills_root: str) -> bool:
    if not isinstance(server, dict):
        return False
    env, args = server.get("env"), server.get("args")
    return (isinstance(env, dict) and env.get("PYTHONPATH") == skills_root
            and isinstance(args, list) and "trace_runtime.mcp_server" in args)


def _configure_cursor(path: Path, command: dict, dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return f"Cursor MCP config is unreadable; left unchanged: {path}"
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        return f"Cursor MCP config has an unsupported shape; left unchanged: {path}"
    servers = data.setdefault("mcpServers", {})
    old = servers.get("trace")
    if old is not None and not _owns(old, command["env"]["PYTHONPATH"]):
        return f"Cursor MCP server name 'trace' is already in use; left unchanged: {path}"
    if old == command:
        return f"Cursor Trace MCP already configured: {path}"
    servers["trace"] = command
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would configure' if dry_run else 'configured'} Cursor Trace MCP -> {path}"


def _remove_cursor(path: Path, skills_root: str, dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"Cursor Trace MCP config missing or unreadable: {path}"
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not _owns(servers.get("trace"), skills_root):
        return f"Cursor Trace MCP entry not owned by this install; left unchanged: {path}"
    if not dry_run:
        del servers["trace"]
        if not servers:
            data.pop("mcpServers", None)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would remove' if dry_run else 'removed'} Cursor Trace MCP entry from {path}"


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


def _configure_codex(path: Path, command: dict, dry_run: bool) -> str:
    try:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        data = _codex_data(text)
    except (OSError, tomllib.TOMLDecodeError):
        return f"Codex config is unreadable TOML; left unchanged: {path}"
    old = (data.get("mcp_servers") or {}).get("trace")
    if old is not None and not _owns(old, command["env"]["PYTHONPATH"]):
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
    return re.sub(r"(?ms)^\[mcp_servers\.trace\]\s*.*?(?=^\[|\Z)", "", text, count=1).lstrip("\n")


def _remove_codex(path: Path, skills_root: str, dry_run: bool) -> str:
    try:
        text = path.read_text(encoding="utf-8")
        data = _codex_data(text)
    except (OSError, tomllib.TOMLDecodeError):
        return f"Codex Trace MCP config missing or unreadable: {path}"
    old = (data.get("mcp_servers") or {}).get("trace")
    if not _owns(old, skills_root):
        return f"Codex Trace MCP entry not owned by this install; left unchanged: {path}"
    if not dry_run:
        path.write_text(_remove_codex_block(text), encoding="utf-8")
    return f"{'would remove' if dry_run else 'removed'} Codex Trace MCP entry from {path}"


def _configure_claude(path: Path, command: dict, dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return f"Claude MCP config is unreadable; left unchanged: {path}"
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        return f"Claude MCP config has an unsupported shape; left unchanged: {path}"
    servers = data.setdefault("mcpServers", {})
    old = servers.get("trace")
    if old is not None and not _owns(old, command["env"]["PYTHONPATH"]):
        return f"Claude MCP server name 'trace' is already in use; left unchanged: {path}"
    if old == command:
        return f"Claude Trace MCP already configured: {path}"
    servers["trace"] = command
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would configure' if dry_run else 'configured'} Claude Trace MCP -> {path}"


def _remove_claude(path: Path, skills_root: str, dry_run: bool) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"Claude Trace MCP config missing or unreadable: {path}"
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not _owns(servers.get("trace"), skills_root):
        return f"Claude Trace MCP entry not owned by this install; left unchanged: {path}"
    if not dry_run:
        del servers["trace"]
        if not servers:
            data.pop("mcpServers", None)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{'would remove' if dry_run else 'removed'} Claude Trace MCP entry from {path}"
