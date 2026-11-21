"""Host-agnostic wake assessment for Trace (ADR-0054 / ADR-0059).

Trace owns *whether* a session should notice pending work and the *what/why*
message. Host hooks only format that message for their SessionStart shape.
Harness skills decide *how* to find and enact — wake does not invent a folder
taxonomy or lock the agent into a scripted cleanup.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .coverage_ledger import coverage_summary
from .find_signals import evaluate_find_signals, first_run_inventory_reason, worktree_list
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


def resolve_helper_script(name: str = "full_pass.py") -> Path | None:
    """Absolute path to a shared helper script shipped beside this package."""
    candidate = Path(__file__).resolve().parent / "scripts" / name
    return candidate if candidate.is_file() else None


def helper_command(project_root: Path | str, *, script: str = "full_pass.py") -> str | None:
    """Shell-ready absolute invocation for the thin wake helper (packaging, not policy)."""
    path = resolve_helper_script(script)
    if path is None:
        return None
    root = Path(project_root).expanduser().resolve()
    py = sys.executable or "python3"
    return f'{py} "{path}" --project-root "{root}"'


def _linked_worktree_count(project_root: Path) -> int:
    try:
        rows = worktree_list(project_root)
    except Exception:
        return 0
    root = project_root.resolve()
    n = 0
    for row in rows:
        raw = str(row.get("path") or "")
        if not raw:
            continue
        try:
            if Path(raw).expanduser().resolve() != root:
                n += 1
        except OSError:
            continue
    return n


def _wake_reasons(
    *,
    pending_hooks: int,
    pending_coverage: int,
    signals_changed: bool,
    inventory_reason: str | None,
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
    if inventory_reason:
        reasons.append(inventory_reason)
    return reasons


def build_wake_message(
    *,
    mode: str,
    reasons: list[str],
    helper_hint: str | None = None,
    needs_inventory: bool = False,
) -> str:
    """Compose a short what/why message (ADR-0054).

    States outcome and where the thin helper lives; skills + harness choose how
    to find storage and enact.
    """
    lines = [
        "Trace wake-up — do this now (about a second; not a full disk scan).",
        "Why: " + ("; ".join(reasons) if reasons else "pending Trace work."),
        f"Mode: {mode}. Always find, decide, and record Item / Actions — that is the work.",
    ]
    if needs_inventory:
        lines.append(
            "Outcome: one-time inventory of existing project-work storage as Item / Actions. "
            "Independent of the current user request — follow session-end / hygienic-setup skills; "
            "do not skip because this edit did not create storage."
        )
    else:
        lines.append(
            "Outcome: drain pending cues, then walk locked Item / Actions "
            "(session-end skill; harness chooses how)."
        )
    lines.append(
        "Remove only after harness ask or exact path+fingerprint approval "
        "(record_only never Trashes)."
    )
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
    inventory_reason: str | None = None
    if needs_inventory:
        inventory_reason = first_run_inventory_reason(
            worktree_count=_linked_worktree_count(root)
        )

    reasons = _wake_reasons(
        pending_hooks=pending_hooks,
        pending_coverage=pending_coverage,
        signals_changed=signals_changed,
        inventory_reason=inventory_reason,
    )
    wake = bool(reasons)

    cmd = helper_command(root)
    if cmd:
        helper_hint = (
            f"Next: prefer `{cmd}` to drain cues / list items, then follow Trace skills "
            "to find and record (harness tools welcome)."
        )
    else:
        helper_hint = (
            "Next: resolve the installed Trace `full_pass.py` beside trace-shared/scripts "
            f'(absolute path + `--project-root "{root}"`), then follow Trace skills.'
        )
    message = (
        build_wake_message(
            mode=mode,
            reasons=reasons,
            helper_hint=helper_hint,
            needs_inventory=needs_inventory,
        )
        if wake
        else ""
    )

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
        "helper_command": cmd,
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
