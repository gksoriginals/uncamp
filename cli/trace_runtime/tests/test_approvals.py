"""Structured item_instruction.approvals load for consent_check."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.approvals import load_project_approvals
from trace_runtime.memory import read_events, write_events_markdown
from trace_runtime.preferences import write_preferences


class ApprovalsTests(unittest.TestCase):
    def test_frontmatter_round_trip_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            mem = root / ".trace" / "memory"
            event = {
                "schema_version": 2,
                "event_id": "e1",
                "event_type": "item_instruction",
                "status": "active",
                "what": {
                    "id": "dist",
                    "kind": "builds",
                    "location": str(root / "dist"),
                    "name": "dist",
                },
                "recommendations": [{"situation": "After build use", "recommendation": "Consider Trash only after approval.",
                    "scope": "Exact dist path.", "conditions": [], "rechecks": [],
                    "evidence": "The build creates dist.", "sources": ["build config"]}],
                "approvals": [{"path": str(root / "dist"), "fingerprint": "fp-dist"}],
                "claim": "observed",
                "agent": {"harness": "test", "session_id": "s"},
                "project": {"id": "p", "consumers": []},
                "created": {"at": "2026-01-01T00:00:00Z", "source": "observed"},
                "correction_of": None,
            }
            write_events_markdown(mem, [event])
            loaded_event = read_events(mem)[0]
            self.assertEqual(loaded_event["approvals"][0]["fingerprint"], "fp-dist")
            loaded = load_project_approvals(root)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["fingerprint"], "fp-dist")

    def test_revoked_approval_on_superseded_revision_is_ignored(self) -> None:
        """Safety: correcting away approvals must stop consent_check skip-ask."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            mem = root / ".trace" / "memory"
            location = str(root / "dist")
            v1 = {
                "schema_version": 2,
                "event_id": "v1",
                "event_type": "item_instruction",
                "status": "active",
                "what": {"id": "dist", "kind": "builds", "location": location, "name": "dist"},
                "recommendations": [{"situation": "After build", "recommendation": "Consider the exact-path move with approval.",
                    "scope": "Exact dist path.", "conditions": [], "rechecks": [],
                    "evidence": "The build creates dist.", "sources": ["build config"]}],
                "approvals": [{"path": location, "fingerprint": "fp-old"}],
                "claim": "observed",
                "agent": {"harness": "test", "session_id": "s1"},
                "project": {"id": "p", "consumers": []},
                "created": {"at": "2026-01-01T00:00:00Z", "source": "observed"},
                "correction_of": None,
            }
            v2 = {
                **v1,
                "event_id": "v2",
                "recommendations": [{"situation": "After build", "recommendation": "Do not move without current user approval.",
                    "scope": "Exact dist path.", "conditions": [], "rechecks": [],
                    "evidence": "No standing approval is retained.", "sources": ["user decision"]}],
                "approvals": [],
                "created": {"at": "2026-01-02T00:00:00Z", "source": "observed"},
                "correction_of": "v1",
                "agent": {"harness": "test", "session_id": "s2"},
            }
            write_events_markdown(mem, [v1, v2])
            loaded = load_project_approvals(root)
            self.assertEqual(
                loaded,
                [],
                f"revoked approval from superseded v1 must not count; got {loaded!r}",
            )


if __name__ == "__main__":
    unittest.main()
