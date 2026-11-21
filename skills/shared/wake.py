"""Host-agnostic wake assessment for Trace (ADR-0054 / ADR-0059).

Trace owns *whether* a session should notice pending work and the *what/why*
message. Host hooks only format that message for their SessionStart shape.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .coverage_ledger import coverage_summary
from .find_signals import evaluate_find_signals
from .hook_queue import list_pending_for_project
from .preferences import read_mode


def assess_project_wake(project_root: Path | str) -> dict[str, Any]:
    """Return wake facts + a short what/why message. Never enacts."""
    root = Path(project_root).expanduser().resolve()
    mode = read_mode(root)
    try:
        pending_queue = list_pending_for_project(root)
    except Exception:
        pending_queue = []
    try:
        coverage = coverage_summary(root)
    except Exception:
        coverage = {"pending_cues": 0}
    try:
        signals = evaluate_find_signals(root, write_baseline=True, refresh=False)
    except Exception:
        signals = {"changed": False, "baseline_written": False}

    pending_hooks = len(pending_queue) if isinstance(pending_queue, list) else 0
    pending_coverage = int(coverage.get("pending_cues") or 0)
    signals_changed = bool(signals.get("changed"))
    wake = bool(pending_hooks or pending_coverage or signals_changed)

    lines = [
        "Trace wake-up: pending cleanup cues or changed project-work signals.",
        f"Mode: {mode}. Always find, decide, and record Item / Actions — that is the work.",
        "Drain pending cues, then walk locked Item / Actions.",
        "Remove only after harness ask or exact path+fingerprint approval.",
        "record_only forbids Trash; default allows consented enact.",
    ]
    if pending_hooks:
        lines.append(f"Pending hook cues: {pending_hooks}.")
    if pending_coverage:
        lines.append(f"Coverage ledger pending sessions: {pending_coverage}.")
    if signals_changed:
        lines.append("find_signals reports changes since the last snapshot.")

    return {
        "schema_version": 1,
        "wake": wake,
        "mode": mode,
        "project_root": str(root),
        "pending_hooks": pending_hooks,
        "pending_coverage": pending_coverage,
        "signals_changed": signals_changed,
        "signals": {
            "changed": signals_changed,
            "baseline_written": bool(signals.get("baseline_written")),
            "path": signals.get("path"),
        },
        "message": "\n".join(lines),
    }


def format_wake_hook_output(assessment: dict[str, Any], *, host: str | None = None) -> dict[str, Any]:
    """Map a wake assessment onto SessionStart JSON shapes.

    Emits both Claude (`hookSpecificOutput.additionalContext`) and Cursor
    (`additional_context`) fields so one script works across hosts. Host is
    informational only — Trace does not invent a third UX surface.
    """
    if not assessment.get("wake"):
        return {}
    message = str(assessment.get("message") or "").strip()
    if not message:
        return {}
    # Dual keys: Claude camelCase nest + Cursor snake_case flat field.
    return {
        "additional_context": message,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": message,
        },
        "trace_host": (host or "").strip() or None,
    }
