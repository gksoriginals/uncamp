#!/usr/bin/env python3
"""Wake helper: drain hooks, peek reconcile hint, list locked Item / Actions.

Does not scan or enact. The coding-agent harness performs relevant discovery
with the tools available in its host and project. `find-signals` remains an
optional, limited storage-facts helper.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.core import atomic_write_text
from trace_runtime.hook_lifecycle import close_abandoned, resolve
from trace_runtime.session import safe_session_id
from trace_runtime.approvals import approvals_from_event, load_project_approvals  # noqa: E402
from trace_runtime.coverage_ledger import coverage_summary, record_pass  # noqa: E402
from trace_runtime.hook_queue import consume_pending  # noqa: E402
from trace_runtime.memory import current_items, default_memory_dir, default_memory_log, read_events  # noqa: E402
from trace_runtime.preferences import peek_reconcile, read_mode  # noqa: E402
from trace_runtime.project_root import skills_may_act, trace_project_root  # noqa: E402
from trace_runtime.trash import open_only_copy_risks  # noqa: E402

# Recording instructions are identical across modes (live: default agents
# deferred the whole pass when removal wording led). Removal is a second line.
_RECORD_NEXT = (
    "This helper is not finished Trace work. Find, decide, and record Item / Actions "
    "— when the table is empty, perform a one-time scoped inventory using the "
    "harness's available tools, then record relevant project-work resources via "
    "`tracectl record` (kind-scoped where shared; decision_reasoning on each). "
    "Do not stop because this edit did not create a resource."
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
    parser.add_argument("--session-id")
    parser.add_argument("--json", action="store_true", help="Print the complete pass report")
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
    _, identifier, _, _, _ = resolve(root, args.session_id)
    close_abandoned(root, exclude=identifier)
    mode = read_mode(root)
    hooks = consume_pending(root, include_unscoped=True, review=True) if args.drain else []
    if hooks:
        record_pass(root, drained=hooks, source="full_pass", status="started")
    hint = peek_reconcile(root)
    items = _items(root)
    coverage = coverage_summary(root)
    trash_risks = open_only_copy_risks(root)
    needs_inventory = len(items) == 0
    setup_review_paths = sorted({
        str((hook.get("meta") or {}).get("changed_path"))
        for hook in hooks
        if hook.get("event") == "setup-file-change"
        and isinstance(hook.get("meta"), dict)
        and (hook.get("meta") or {}).get("changed_path")
    })
    # Keep this compatibility field empty: inventory discovery belongs to the
    # harness, not an implicit fixed Trace scanner.
    inventory_work: list[dict] = []
    payload = {
        "ok": True,
        "project_root": str(root),
        "mode": mode,
        "hooks_drained": hooks,
        "reconcile_hint": hint,
        "coverage": coverage,
        "trash_only_copy_risks": trash_risks,
        "find_signals_path": None,
        "standing_approvals": load_project_approvals(root),
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "path": row.get("path"),
                "action": row.get("action"),
                "approvals": row.get("approvals") or [],
                "anchor": row.get("anchor"),
                "runtime_identity": row.get("runtime_identity"),
            }
            for row in items
        ],
        "needs_inventory": needs_inventory,
        "setup_review_paths": setup_review_paths,
        "inventory_work": inventory_work,
        "next": _next_text(mode, needs_inventory=needs_inventory)
        + (" Review agent-observed setup changes: " + ", ".join(setup_review_paths) + "." if setup_review_paths else ""),
    }
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.json:
        print(data)
    else:
        details = Path(".trace") / "tmp" / (safe_session_id(identifier) + ".full-pass.json")
        (root / details).parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(root / details, data + "\n")
        print(f"Trace {mode} · {len(items)} items · {len(hooks)} cues")
        if needs_inventory:
            print("Find project-work resources with the harness and record them with tracectl record.")
        else:
            print("Run tracectl items to walk Item / Actions.")
        if setup_review_paths or hint or trash_risks or payload["standing_approvals"]:
            print("Review the pass details for setup changes, reconciliation or disk safety.")
        print(f"Pass details {details} · tracectl formats items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
