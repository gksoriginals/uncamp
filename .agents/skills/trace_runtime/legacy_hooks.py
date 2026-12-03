"""Remove registrations left by older Trace installers."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile

from .core import atomic_write_text

HOST_CONFIGS = {
    "claude": ".claude/settings.json",
    "codex": ".codex/hooks.json",
    "cursor": ".cursor/hooks.json",
    "antigravity": ".gemini/config/hooks.json",
    "gemini": ".gemini/settings.json",
    "copilot": ".copilot/hooks/trace.json",
    "devin": ".codeium/windsurf/hooks.json",
    "kiro": ".kiro/hooks/trace.json",
    "junie": ".junie/config.json",
    "factory": ".factory/hooks.json",
    "goose": ".agents/plugins/trace/hooks/hooks.json",
}
HOST_SCRIPTS = {
    "amp": (".config/amp/plugins/trace.ts",),
    "opencode": (".config/opencode/plugins/trace.js",),
    "cline": (".cline/hooks/TaskStart", ".cline/hooks/TaskComplete"),
}
TRACE_COMMAND = re.compile(
    r"(?:^|[\s/\"'])(?:"
    r"\.trace/(?:bin/trace-hook|hooks/(?:enqueue|resolve_shared|cue_context)\.py)"
    r"|plugins/trace/hooks/(?:enqueue|resolve_shared|cue_context)\.py"
    r")(?:$|[\s\"'])"
)


def project_hook_configs(project: Path) -> list[Path]:
    return [project / relative for relative in (
        ".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json", ".cursor/hooks.json",
    )]


def _clean_entries(entries: list) -> list:
    preserved = []
    for row in entries:
        if isinstance(row, dict):
            action = row.get("action")
            command = action.get("command") if isinstance(action, dict) else row.get("command")
            if TRACE_COMMAND.search(str(command or "")):
                continue
            if isinstance(row.get("hooks"), list):
                inner = _clean_entries(row["hooks"])
                if inner != row["hooks"]:
                    if not inner:
                        continue
                    row = {**row, "hooks": inner}
        preserved.append(row)
    return preserved


def remove_legacy_hooks(path: Path) -> Path | None:
    """Back up original bytes before removing only recognized Trace commands."""
    if path.is_symlink() or not path.is_file():
        return None
    original = path.read_bytes()
    data = json.loads(original)
    if not isinstance(data, dict):
        return None
    hooks = data.get("hooks")
    if isinstance(hooks, list):
        cleaned = _clean_entries(hooks)
    elif isinstance(hooks, dict):
        cleaned = dict(hooks)
        for event, entries in hooks.items():
            if isinstance(entries, list) and (kept := _clean_entries(entries)) != entries:
                if kept:
                    cleaned[event] = kept
                else:
                    cleaned.pop(event)
    else:
        return None
    if cleaned == hooks:
        return None
    if cleaned:
        data["hooks"] = cleaned
    else:
        del data["hooks"]
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.trace-backup-",
                                     delete=False) as backup:
        backup.write(original)
        backup.flush()
        os.fsync(backup.fileno())
    if path.is_symlink() or path.read_bytes() != original:
        raise RuntimeError(f"Legacy config changed during backup: {path}")
    atomic_write_text(path, json.dumps(data, indent=2) + "\n")
    return Path(backup.name)
