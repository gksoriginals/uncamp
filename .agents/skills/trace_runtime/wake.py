"""SessionStart context for Trace (lean session start).

One fixed line: the agent records what it starts from its own knowledge with one
small call. There is no inventory, help, doctor, status or formats exploration at
start; SessionEnd's own snapshot and diff stop whatever the agent did not record.
"""

from __future__ import annotations

import json
import shlex
from typing import Any


def session_cue(identifier: str, cli: str, *, late: bool = False) -> str:
    """The one SessionStart line, identical for every host."""
    session = shlex.quote(identifier)
    note = json.dumps({"pid": "PID", "kind": "dev-server"}).replace('"PID"', "PID")
    line = (f"Trace session {identifier}: if you start something that keeps running, record it with "
            f"`{cli} note-workload --session-id {session} --file -` and {note}. If the user wants it kept, "
            f"add \"keep\": true and launch it detached from your shell so it outlives the command; "
            f"Trace stops the rest at session end.")
    return line + (" This session opened late." if late else "")


def format_wake_hook_output(message: str) -> dict[str, Any]:
    """Map the cue onto SessionStart JSON shapes (Claude and Cursor/Codex fields)."""
    message = message.strip()
    if not message:
        return {}
    return {
        "additional_context": message,
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message},
    }
