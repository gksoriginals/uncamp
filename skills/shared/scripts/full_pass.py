#!/usr/bin/env python3
"""Wake helper: drain hooks, peek reconcile hint, list locked Item / Actions.

Does not enact. The coding agent walks the returned items (or inventory_work)
and records / enacts per Trace skills. Also refreshes the full find-signals
snapshot for later cheap SessionStart diffs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.approvals import approvals_from_event, load_project_approvals  # noqa: E402
from shared.coverage_ledger import coverage_summary, record_pass  # noqa: E402
from shared.find_signals import evaluate_find_signals, inventory_work_from_signals  # noqa: E402
from shared.hook_queue import drain_hooks  # noqa: E402
from shared.items import current_items  # noqa: E402
from shared.memory import default_memory_dir, default_memory_log, read_events  # noqa: E402
from shared.preferences import read_mode  # noqa: E402
from shared.project_root import trace_project_root  # noqa: E402
from shared.project_scope import skills_may_act  # noqa: E402
from shared.reconcile_hint import peek_reconcile  # noqa: E402
from shared.trash_ledger import open_only_copy_risks  # noqa: E402

# Recording instructions are identical across modes (live: default agents
# deferred the whole pass when removal wording led). Removal is a second line.
_RECORD_NEXT = (
    "This helper is not finished Trace work. Find, decide, and record Item / Actions "
    "— including a first inventory when items is empty: record each inventory_work "
    "entry (and any other project-work storage you find) via the memory writer / "
    "record.py (kind-scoped where shared; decision_reasoning on each). "
    "Do not stop because this edit did not create storage."
)
_REMOVAL_NEXT = {
    "default": (
        "Removals (separate from recording): only after harness ask or exact "
        "path+fingerprint (consent_check --from-memory). Consume reconcile hint "
        "after the walk. Tool-native cleanup: harness chooses how; record tool_removed."
    ),
    "record_only": (
        "Removals (separate from recording): record_only forbids Trash and "
        "tool-native remove. Consume reconcile hint after the walk."
    ),
}


def _items(root: Path) -> list[dict]:
    source = default_memory_dir(root)
    if not source.exists():
        source = default_memory_log(root)
    if not source.exists():
        return []
    events = read_events(source)
    by_id = {e.get("event_id"): e for e in events if e.get("event_id")}
    rows = current_items(events, project_root=root)
    for row in rows:
        event = by_id.get(row.get("event_id"))
        row["approvals"] = approvals_from_event(event)
    return rows


def _next_text(mode: str, *, needs_inventory: bool) -> str:
    removal = _REMOVAL_NEXT.get(mode, _REMOVAL_NEXT["default"])
    lead = _RECORD_NEXT
    if needs_inventory:
        lead = (
            "First inventory required (no Item / Actions yet). " + lead
        )
    return f"{lead} {removal}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--drain",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Drain hook queues for this project (default: true)",
    )
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "skills_may_act:false",
                    "project_root": str(root),
                    "hint": "Project is not Trace-configured or is opted out.",
                }
            )
        )
        return 2
    mode = read_mode(root)
    hooks = drain_hooks(root) if args.drain else []
    if hooks:
        record_pass(root, drained=hooks, source="full_pass", status="started")
    hint = peek_reconcile(root)
    items = _items(root)
    coverage = coverage_summary(root)
    trash_risks = open_only_copy_risks(root)
    # Full refresh so SessionStart cheap diffs have a complete baseline afterward.
    signals_current: dict = {}
    signals_path = None
    try:
        signals = evaluate_find_signals(
            root, write_baseline=True, refresh=True, profile="full"
        )
        signals_path = signals.get("path")
        signals_current = signals.get("current") or {}
    except Exception:
        signals_current = {}
        signals_path = None

    needs_inventory = len(items) == 0
    inventory_work = (
        inventory_work_from_signals(signals_current, project_root=root)
        if needs_inventory
        else []
    )

    payload = {
        "ok": True,
        "project_root": str(root),
        "mode": mode,
        "hooks_drained": hooks,
        "reconcile_hint": hint,
        "coverage": coverage,
        "trash_only_copy_risks": trash_risks,
        "find_signals_path": signals_path,
        "standing_approvals": load_project_approvals(root),
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "path": row.get("path"),
                "action": row.get("action"),
                "approvals": row.get("approvals") or [],
            }
            for row in items
        ],
        "needs_inventory": needs_inventory,
        "inventory_work": inventory_work,
        "next": _next_text(mode, needs_inventory=needs_inventory),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
