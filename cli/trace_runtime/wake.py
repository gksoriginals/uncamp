"""SessionStart context for Trace (lean session start).

The short wake line covers the process hook handoff. The session-end skill handles
other persistent project resources through project memory and native documentation.
"""

from __future__ import annotations

import json
import shlex
from typing import Any


def session_cue(identifier: str, cli: str, *, late: bool = False) -> str:
    """The one SessionStart line, identical for every host."""
    session = shlex.quote(identifier)
    note = json.dumps({"pid": "PID"}).replace('"PID"', "PID")
    line = (f"Trace session {identifier}: record any process that may outlive this session with "
            f"`{cli} note-workload --session-id {session} --file -` and {note}. Add \"keep\": true only if "
            "the user asks. If work changes a persistent resource, use Trace's session-end skill before "
            "finishing to review it with the project docs; hooks handle eligible processes only.")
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
