"""Structured item_instruction.approvals load for consent_check."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.approvals import load_project_approvals, validate_approvals_field
from shared.memory import read_events, write_events_markdown
from shared.preferences import write_preferences


class ApprovalsTests(unittest.TestCase):
    def test_validate_and_load(self) -> None:
        rows = validate_approvals_field(
            [{"path": "/tmp/dist", "fingerprint": "abc", "scope": "exact", "source": "test"}]
        )
        self.assertEqual(rows[0]["path"], "/tmp/dist")
        self.assertEqual(rows[0]["fingerprint"], "abc")
        self.assertEqual(rows[0]["scope"], "exact")

    def test_frontmatter_round_trip_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            mem = root / ".trace" / "memory"
            event = {
                "schema_version": 1,
                "event_id": "e1",
                "event_type": "item_instruction",
                "status": "active",
                "what": {
                    "id": "dist",
                    "kind": "builds",
                    "location": str(root / "dist"),
                    "name": "dist",
                },
                "action": "Trash when approved.",
                "why": "regenerable",
                "approvals": [{"path": str(root / "dist"), "fingerprint": "fp-dist"}],
                "claim": "observed",
                "agent": {"harness": "test", "session_id": "s"},
                "project": {"id": "p", "consumers": []},
                "created": {"at": "2026-01-01T00:00:00Z", "source": "observed"},
                "can_go_when": "approved",
                "evidence_ids": ["live-setup"],
                "correction_of": None,
            }
            write_events_markdown(mem, [event])
            loaded_event = read_events(mem)[0]
            self.assertEqual(loaded_event["approvals"][0]["fingerprint"], "fp-dist")
            loaded = load_project_approvals(root)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["fingerprint"], "fp-dist")


if __name__ == "__main__":
    unittest.main()
