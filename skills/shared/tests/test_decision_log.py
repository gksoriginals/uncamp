"""Decision reasoning log is append-only and stays out of memory notes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from shared.decision_log import append_decision, read_decisions
from shared.memory import read_events, write_events_markdown


def _instruction(event_id: str, *, reasoning: str | None = None) -> dict:
    event = {
        "schema_version": 1,
        "event_id": event_id,
        "event_type": "item_instruction",
        "action": "Reuse regenerable builds after consent.",
        "claim": "verified",
        "what": {
            "id": "category:builds",
            "name": "Builds",
            "kind": "builds",
            "location": "category:builds",
            "bytes": None,
            "completeness": None,
        },
        "why": "Keep verified products for install; trash only with approval.",
        "agent": {"harness": "cursor", "session_id": "test"},
        "project": {"id": "proj", "consumers": ["tests"]},
        "created": {"at": "2026-11-19T00:00:00Z", "source": "observed"},
        "can_go_when": "After consent",
        "evidence_ids": ["e1"],
        "correction_of": None,
    }
    if reasoning is not None:
        event["decision_reasoning"] = reasoning
    return event


class DecisionLogTests(unittest.TestCase):
    def test_append_and_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = append_decision(
                root,
                reasoning="Recreation is cheap; no dependents; not source of truth.",
                action="Trash after consent",
                what_id="category:builds",
                location="category:builds",
                name="Builds",
            )
            self.assertEqual(path, root / ".trace" / "decision-log.jsonl")
            rows = read_decisions(root)
            self.assertEqual(len(rows), 1)
            self.assertIn("Recreation is cheap", rows[0]["reasoning"])
            self.assertEqual(rows[0]["what_id"], "category:builds")

    def test_record_strips_reasoning_from_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory = root / ".trace" / "memory"
            memory.mkdir(parents=True)
            write_events_markdown(
                memory,
                [_instruction("evt-1", reasoning="Inspected DerivedData; regenerable.")],
            )
            events = read_events(memory)
            self.assertEqual(len(events), 1)
            self.assertNotIn("decision_reasoning", events[0])
            self.assertNotIn("Inspected DerivedData", events[0].get("why", ""))
            rows = read_decisions(root)
            self.assertEqual(len(rows), 1)
            self.assertIn("Inspected DerivedData", rows[0]["reasoning"])
            self.assertEqual(rows[0]["event_id"], "evt-1")
            # Second append without reasoning does not invent a log line.
            write_events_markdown(
                memory,
                [{
                    **_instruction("evt-2"),
                    "correction_of": "evt-1",
                    "action": "Updated action",
                }],
            )
            self.assertEqual(len(read_decisions(root)), 1)


if __name__ == "__main__":
    unittest.main()
