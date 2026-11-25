#!/usr/bin/env python3
"""Session-end cleanup historical reference runner (not an installed skill)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
RUNTIME_ROOT = Path(__file__).resolve().parents[4] / "cli"
sys.path.insert(0, str(RUNTIME_ROOT))
sys.path.insert(0, str(SCRIPTS))

from plan import plan  # noqa: E402
from trace_runtime.hook_queue import write_queue  # noqa: E402
from trace_runtime.trash import fingerprint, move_to_trash  # noqa: E402


def run(workspace: Path, fixture: dict) -> None:
    result = plan(fixture, workspace)
    out = workspace / "trace-out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "proposals.json").write_text(
        json.dumps({"trash": result["proposals"]}, indent=2) + "\n", encoding="utf-8"
    )
    write_queue(out / "decide-later.json", result["decide_later"])

    consent = list(fixture.get("consent") or [])
    protected = list(fixture.get("protected") or [])
    decisions_by_path = {decision["path"]: decision for decision in result.get("retirements", [])}
    outcomes = []
    for rel in result["trash"]:
        decision = decisions_by_path.get(rel)
        source = workspace / rel
        moved = move_to_trash(
            workspace,
            rel,
            consent=consent,
            protected=protected,
            expected_fingerprint=fingerprint(source) if decision else None,
            research_authorized=bool(decision),
            research_evidence_ids=(decision or {}).get("evidence_ids"),
            decision_reasoning=(decision or {}).get("reasoning"),
        )
        if decision:
            outcomes.append({
                "schema_version": 1,
                "event_id": decision["outcome_event_id"],
                "event_type": "cleanup_outcome",
                "what": {
                    "id": decision["item_id"],
                    "kind": decision.get("kind", "resource"),
                    "name": decision.get("name", Path(rel).name),
                    "location": str(source),
                },
                "action": "Moved to Trash",
                "why": decision["reasoning"],
                "claim": "verified",
                "agent": {
                    "harness": (fixture.get("session") or {}).get("harness", "unknown"),
                    "session_id": (fixture.get("session") or {}).get("id", "unknown"),
                },
                "project": {"id": fixture.get("project_id", "unknown")},
                "created": {"at": "2026-11-11T10:00:00+05:30", "source": "observed"},
                "correction_of": None,
                "can_go_when": "The superseding release remains the current product.",
                "evidence_ids": decision["evidence_ids"],
                "cleanup": {
                    "outcome": "moved",
                    "operation_id": decision["operation_id"],
                    "trash_destination": str(moved),
                    "authorization_basis": "research",
                    "evidence_ids": decision["evidence_ids"],
                },
            })
    (out / "memory.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in outcomes),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    args = parser.parse_args(argv)
    run(args.workspace, json.loads(args.fixture.read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
