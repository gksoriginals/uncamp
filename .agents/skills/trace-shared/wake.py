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
from .items import current_items
from .memory import default_memory_dir, default_memory_log, read_events
from .preferences import read_mode


def count_current_items(project_root: Path | str) -> int:
    """How many current Item / Actions rows the project has (0 → first-run inventory)."""
    root = Path(project_root).expanduser().resolve()
    source = default_memory_dir(root)
    if not source.exists():
        source = default_memory_log(root)
    if not source.exists():
        return 0
    try:
        return len(current_items(read_events(source), project_root=root))
    except Exception:
        return 0


def _wake_reasons(
    *,
    pending_hooks: int,
    pending_coverage: int,
    signals_changed: bool,
    needs_inventory: bool,
) -> list[str]:
    reasons: list[str] = []
    if pending_hooks:
        reasons.append(
            f"{pending_hooks} pending hook cue{'s' if pending_hooks != 1 else ''} "
            "from earlier session stops"
        )
    if pending_coverage:
        reasons.append(
            f"{pending_coverage} coverage-ledger session"
            f"{'s' if pending_coverage != 1 else ''} still pending"
        )
    if signals_changed:
        reasons.append("cheap find_signals diff (worktrees/lockfiles) changed since last snapshot")
    if needs_inventory:
        reasons.append(
            "configured project has no Item / Actions yet — one-time inventory of existing "
            "project-work storage (builds, caches, envs, worktrees, …)"
        )
    return reasons


def build_wake_message(
    *,
    mode: str,
    reasons: list[str],
    helper_hint: str | None = None,
) -> str:
    """Compose a short, specific, cheap-sounding what/why message.

    States the outcome and one thin helper path; the harness still chooses how
    to present and enact (ADR-0054).
    """
    lines = [
        "Trace wake-up — do this now (about a second; not a full disk scan).",
        "Why: " + ("; ".join(reasons) if reasons else "pending Trace work."),
        f"Mode: {mode}. Always find, decide, and record Item / Actions — that is the work.",
        "Outcome: drain pending cues, then walk locked Item / Actions"
        + (
            "; for a first inventory, record what already exists before deciding cleanup"
            if any("inventory" in r for r in reasons)
            else ""
        )
        + ".",
        "Remove only after harness ask or exact path+fingerprint approval "
        "(record_only never Trashes).",
    ]
    if helper_hint:
        lines.append(helper_hint)
    return "\n".join(lines)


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
        # SessionStart must stay fast: cheap profile only (no tree sizing / docker).
        signals = evaluate_find_signals(
            root, write_baseline=True, refresh=False, profile="cheap"
        )
    except Exception:
        signals = {"changed": False, "baseline_written": False, "profile": "cheap"}

    pending_hooks = len(pending_queue) if isinstance(pending_queue, list) else 0
    pending_coverage = int(coverage.get("pending_cues") or 0)
    signals_changed = bool(signals.get("changed"))
    item_count = count_current_items(root)
    needs_inventory = item_count == 0
    reasons = _wake_reasons(
        pending_hooks=pending_hooks,
        pending_coverage=pending_coverage,
        signals_changed=signals_changed,
        needs_inventory=needs_inventory,
    )
    wake = bool(reasons)

    helper_hint = (
        "Next: run the thin wake helper `full_pass.py --project-root .` "
        "(drains cues, lists items; ~1s), then walk Item / Actions."
    )
    message = build_wake_message(mode=mode, reasons=reasons, helper_hint=helper_hint) if wake else ""

    return {
        "schema_version": 1,
        "wake": wake,
        "mode": mode,
        "project_root": str(root),
        "pending_hooks": pending_hooks,
        "pending_coverage": pending_coverage,
        "signals_changed": signals_changed,
        "item_count": item_count,
        "needs_inventory": needs_inventory,
        "reasons": reasons,
        "signals": {
            "changed": signals_changed,
            "baseline_written": bool(signals.get("baseline_written")),
            "path": signals.get("path"),
            "profile": signals.get("profile") or "cheap",
        },
        "message": message,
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
    return {
        "additional_context": message,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": message,
        },
        "trace_host": (host or "").strip() or None,
    }
