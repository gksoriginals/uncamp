"""Host-agnostic wake assessment for Trace (ADR-0054 / ADR-0059).

Trace owns *whether* a session should notice pending work and the *what/why*
message. Host hooks only format that message for their SessionStart shape.
Harness skills decide *how* to find and enact — wake does not invent a folder
taxonomy or lock the agent into a scripted cleanup.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .coverage_ledger import coverage_summary
from .hook_queue import list_pending_for_project
from .items import current_items
from .memory import default_memory_dir, default_memory_log, read_events
from .preferences import read_mode
from .reconcile_hint import peek_reconcile

# Subcommand name for the thin PATH CLI (skills/shared/scripts/tracectl).
# Named tracectl — macOS ships /usr/bin/trace.
_FULL_PASS_CLI = "full-pass"
_TRACE_CLI_NAME = "tracectl"
_TRACE_CLI_MARKER = "trace-helpers"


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


def _first_inventory_reason() -> str:
    return (
        "Not about your current edit: this configured project has no Item / Actions yet. "
        "One-time inventory of relevant project-work resources. Independent of the current "
        "user request, use the tools available in this coding-agent harness and project; "
        "Trace does not prescribe a discovery tool or folder names."
    )


def _installed_shared_roots() -> list[Path]:
    """Host skill installs first — not the dogfood repo via skills_source.txt."""
    home = Path.home()
    return [
        home / ".claude" / "skills" / "trace-shared",
        home / ".cursor" / "skills" / "trace-shared",
        home / ".agents" / "skills" / "trace-shared",
        home / ".gemini" / "antigravity" / "skills" / "trace-shared",
        Path(__file__).resolve().parent,
    ]


def resolve_helper_script(name: str = "full_pass.py") -> Path | None:
    """Absolute path to a helper under an *installed* shared tree when possible.

    Prefer ~/.claude|cursor|agents/skills/trace-shared so wake commands work on
    machines without the Trace repo checkout (skills_source.txt points at the repo).
    """
    for root in _installed_shared_roots():
        candidate = root / "scripts" / name
        if candidate.is_file():
            try:
                return candidate.resolve()
            except OSError:
                return candidate
    return None


def _is_trace_cli(path: Path) -> bool:
    """True when path is Trace's thin helper CLI (not an unrelated binary named trace)."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return _TRACE_CLI_MARKER in text


def resolve_trace_cli() -> Path | None:
    """Installed or packaged `tracectl` suitable for harness allow-rules."""
    home = Path.home()
    candidates: list[Path] = [
        home / ".local" / "bin" / _TRACE_CLI_NAME,
        Path(__file__).resolve().parent / "scripts" / _TRACE_CLI_NAME,
    ]
    which = shutil.which(_TRACE_CLI_NAME)
    if which:
        candidates.append(Path(which))
    seen: set[str] = set()
    for raw in candidates:
        try:
            path = raw.expanduser().resolve()
        except OSError:
            continue
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if not path.is_file() or not _is_trace_cli(path):
            continue
        if os.access(path, os.X_OK) or path.name == _TRACE_CLI_NAME:
            return path
    return None


def helper_command(project_root: Path | str, *, script: str = "full_pass.py") -> str | None:
    """Shell-ready wake helper invocation (packaging, not policy).

    Prefer PATH/`~/.local/bin` `tracectl` (stable allow-rule; not macOS
    `/usr/bin/trace`). Else `python3` + absolute `full_pass.py` — never
    `sys.executable`.
    """
    root = Path(project_root).expanduser().resolve()
    want_full_pass = script in {"full_pass.py", "full_pass", "full-pass"}
    if want_full_pass:
        which = shutil.which(_TRACE_CLI_NAME)
        if which:
            which_path = Path(which)
            if _is_trace_cli(which_path):
                return f'{_TRACE_CLI_NAME} {_FULL_PASS_CLI} --project-root "{root}"'
        known = Path.home() / ".local" / "bin" / _TRACE_CLI_NAME
        if known.is_file() and _is_trace_cli(known):
            return f'"{known}" {_FULL_PASS_CLI} --project-root "{root}"'

    path = resolve_helper_script("full_pass.py" if want_full_pass else script)
    if path is None:
        return None
    return f'python3 "{path}" --project-root "{root}"'


def _wake_reasons(
    *,
    pending_hooks: int,
    pending_coverage: int,
    reconcile_pending: bool,
    inventory_reason: str | None,
    setup_review_paths: list[str] | None = None,
) -> list[str]:
    reasons: list[str] = []
    if pending_hooks:
        reasons.append(
            f"{pending_hooks} pending hook cue{'s' if pending_hooks != 1 else ''} "
            "from earlier session stops"
        )
    if setup_review_paths:
        reasons.append("agent-observed project setup changes need harness review: " + ", ".join(setup_review_paths))
    if pending_coverage:
        reasons.append(
            f"{pending_coverage} coverage-ledger session"
            f"{'s' if pending_coverage != 1 else ''} still pending"
        )
    if reconcile_pending:
        reasons.append("a pending project reconciliation needs the current Item / Actions reviewed")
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
    to find project resources and enact.
    """
    # Recording copy is identical for every mode (live: default agents deferred
    # the whole pass when removal wording led). Removal is a separate line.
    lines = [
        "Trace wake-up — do this now (about a second; not a full disk scan).",
        "Why: " + ("; ".join(reasons) if reasons else "pending Trace work."),
        "Always find, decide, and record Item / Actions — that is the work "
        f"(mode={mode}).",
    ]
    if needs_inventory:
        lines.append(
            "Outcome: one-time inventory of relevant project-work resources as Item / Actions. "
            "Independent of the current user request — follow session-end / hygienic-setup skills; "
            "do not skip because this edit did not create a resource. "
            "The coding-agent harness chooses how to inspect this project and records relevant findings via the memory writer."
        )
    else:
        lines.append(
            "Outcome: drain pending cues, then walk locked Item / Actions and record "
            "anything still missing (session-end skill; harness chooses how)."
        )
    if mode == "record_only":
        lines.append("Removals (separate): record_only never Trashes.")
    else:
        lines.append(
            "Removals (separate): only after harness ask or exact path+fingerprint."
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
        reconcile_pending = peek_reconcile(root) is not None
    except Exception:
        reconcile_pending = False
    pending_hooks = len(pending_queue) if isinstance(pending_queue, list) else 0
    setup_review_paths = sorted({
        str((row.get("meta") or {}).get("changed_path"))
        for row in pending_queue
        if row.get("event") == "setup-file-change"
        and isinstance(row.get("meta"), dict)
        and (row.get("meta") or {}).get("changed_path")
    })
    pending_coverage = int(coverage.get("pending_cues") or 0)
    item_count = count_current_items(root)
    needs_inventory = item_count == 0
    inventory_reason: str | None = None
    if needs_inventory:
        inventory_reason = _first_inventory_reason()

    reasons = _wake_reasons(
        pending_hooks=pending_hooks,
        pending_coverage=pending_coverage,
        reconcile_pending=reconcile_pending,
        inventory_reason=inventory_reason,
        setup_review_paths=setup_review_paths,
    )
    wake = bool(reasons)

    cmd = helper_command(root)
    if cmd:
        helper_hint = (
            f"Next: run `{cmd}` to drain cues / list items — that helper is not finished work. "
            "Then the harness chooses how to inspect relevant project resources, decides, and records Item / Actions per Trace skills."
        )
    else:
        helper_hint = (
            "Next: run `tracectl full-pass` if on PATH, else "
            f'`python3` + absolute `full_pass.py` with `--project-root "{root}"`. '
            "The helper is not finished work — then the harness chooses how to inspect, decide, and record per Trace skills."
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
        "setup_review_paths": setup_review_paths,
        "pending_coverage": pending_coverage,
        "reconcile_pending": reconcile_pending,
        "item_count": item_count,
        "needs_inventory": needs_inventory,
        "helper_command": cmd,
        "reasons": reasons,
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
