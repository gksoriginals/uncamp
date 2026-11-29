"""Situation-based resource guidance is the only current item model."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.core import SchemaError
from trace_runtime.memory import current_items, read_events, write_events_markdown


class ResourceGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.memory = self.root / ".trace/memory"
        self.event = {
            "schema_version": 2, "event_id": "guidance-1", "event_type": "item_instruction",
            "what": {"id": "build-output", "name": "Build output", "kind": "generated build output",
                     "location": str(self.root / "build")},
            "recommendations": [self.recommendation("After checks", "Move exact output to Trash")],
            "claim": "verified", "agent": {"harness": "codex", "session_id": "session"},
            "project": {"id": "fixture", "consumers": []},
            "created": {"at": "2026-11-28T10:00:00Z", "source": "observed"},
            "correction_of": None,
        }

    @staticmethod
    def recommendation(situation, recommendation):
        return {"situation": situation, "recommendation": recommendation,
                "scope": "This exact project resource.", "conditions": ["The checks have finished."],
                "rechecks": ["Confirm the exact path and no active consumers."],
                "evidence": "The project runner creates this generated output.",
                "sources": ["scripts/check.py", "user direction"]}

    def test_round_trip_preserves_multiple_situations_for_one_resource(self):
        second = self.recommendation("While debugging", "Keep the output available")
        self.event["recommendations"].append(second)
        write_events_markdown(self.memory, [self.event])
        rows = current_items(read_events(self.memory))
        self.assertEqual(len(rows), 1)
        self.assertEqual([r["situation"] for r in rows[0]["recommendations"]], ["After checks", "While debugging"])
        self.assertEqual(rows[0]["location"], str(self.root / "build"))

    def test_legacy_action_why_guidance_is_rejected(self):
        legacy = copy.deepcopy(self.event)
        legacy["schema_version"] = 1
        legacy["action"] = "Clean it"
        legacy["why"] = "Old record"
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [legacy])

    def test_global_action_and_why_are_rejected_even_with_recommendations(self):
        old_shape = copy.deepcopy(self.event)
        old_shape["action"] = "Keep"
        old_shape["why"] = "Project context"
        with self.assertRaisesRegex(SchemaError, "unsupported resource guidance fields"):
            write_events_markdown(self.memory, [old_shape])

    def test_each_recommendation_requires_evidence_and_sources(self):
        invalid = copy.deepcopy(self.event)
        invalid["recommendations"][0].pop("sources")
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [invalid])

    def test_compare_and_swap_revision_keeps_history_and_current_situations(self):
        write_events_markdown(self.memory, [self.event])
        revised = copy.deepcopy(self.event)
        revised.update(event_id="guidance-2", correction_of="guidance-1")
        revised["recommendations"].append(self.recommendation("During a build", "Keep it in use"))
        write_events_markdown(self.memory, [revised])
        events = read_events(self.memory)
        self.assertEqual(len(events), 2)
        self.assertEqual(current_items(events)[0]["event_id"], "guidance-2")
        stale = copy.deepcopy(revised)
        stale.update(event_id="guidance-stale", correction_of=None)
        with self.assertRaisesRegex(SchemaError, "changed since"):
            write_events_markdown(self.memory, [stale])

    def test_non_guidance_outcomes_do_not_create_resource_rows(self):
        write_events_markdown(self.memory, [self.event])
        outcome = {"schema_version": 1, "event_id": "outcome-1", "event_type": "cleanup_outcome",
                   "what": self.event["what"], "action": "Moved", "why": "Verified move.",
                   "claim": "verified", "agent": self.event["agent"], "project": self.event["project"],
                   "created": self.event["created"], "can_go_when": "Already complete.",
                   "evidence_ids": ["receipt"], "correction_of": None,
                   "cleanup": {"outcome": "kept", "operation_id": "op-1"}}
        write_events_markdown(self.memory, [outcome])
        self.assertEqual(len(current_items(read_events(self.memory))), 1)
