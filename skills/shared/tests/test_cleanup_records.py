"""Optional cleanup evidence must survive storage without inventing successful work."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.frontmatter import event_to_frontmatter, frontmatter_to_event, dump_frontmatter, load_frontmatter
from shared.schemas import validate_memory_event, SchemaError


class CleanupRecordsTests(unittest.TestCase):
    def event(self):
        return {
            "schema_version": 1, "event_id": "cleanup-1", "event_type": "cleanup_outcome",
            "what": {"id": "a", "kind": "build", "location": "/fixture/out", "bytes": 100, "completeness": "known"},
            "why": "Moved approved output to Trash", "claim": "observed",
            "agent": {"harness": "codex", "session_id": "s"}, "project": {"id": "p"},
            "created": {"at": "2026-11-14T12:00:00Z", "source": "observed"},
            "can_go_when": "Already moved; retain the receipt for recovery", "evidence_ids": ["receipt-1"],
            "correction_of": None,
            "cleanup": {"outcome": "moved", "operation_id": "op-1", "trash_destination": "/fixture/trash/out"},
        }

    def test_structured_outcome_survives_markdown(self):
        event = self.event()
        validate_memory_event(event)
        meta, body = event_to_frontmatter(event)
        decoded_meta, decoded_body = load_frontmatter(dump_frontmatter(meta, body))
        result = frontmatter_to_event(decoded_meta, decoded_body)
        self.assertEqual(result["cleanup"], event["cleanup"])
        self.assertEqual(result["what"]["bytes"], 100)

    def test_incomplete_review_cannot_claim_nothing_to_clean(self):
        event = self.event()
        event["what"]["bytes"] = 0
        event["cleanup"] = {"outcome": "nothing_to_clean", "operation_id": "review-1"}
        with self.assertRaises(SchemaError): validate_memory_event(event)
        event["cleanup"].update(scope_complete=True, reviewed_paths=["/fixture/out"])
        validate_memory_event(event)

    def test_successful_move_needs_an_actual_destination(self):
        event = self.event()
        del event["cleanup"]["trash_destination"]
        with self.assertRaises(SchemaError): validate_memory_event(event)
        legacy = copy.deepcopy(event)
        del legacy["cleanup"]
        validate_memory_event(legacy)

    def test_stopped_workload_keeps_exact_identity_without_storage_savings(self):
        event = self.event()
        event["what"].update(
            id="dev-server-session-42",
            kind="process",
            name="Project development server",
            location="process://pid/4242/start/2026-11-21T12:00:00Z",
            bytes=None,
            completeness="unknown",
        )
        event["action"] = "Stopped"
        event["why"] = "Stopped only after the harness rechecked this session-owned process instance and found no consumer. Restart with the project dev task."
        event["evidence_ids"] = ["native-stop-receipt-1", "session-launch-turn-2"]
        event["cleanup"] = {"outcome": "stopped", "operation_id": "stop-op-1", "tool": "project dev task"}
        validate_memory_event(event)
        meta, body = event_to_frontmatter(event)
        decoded_meta, decoded_body = load_frontmatter(dump_frontmatter(meta, body))
        result = frontmatter_to_event(decoded_meta, decoded_body)
        self.assertEqual(result["cleanup"]["outcome"], "stopped")
        self.assertEqual(result["what"]["location"], event["what"]["location"])

    def test_stopped_workload_cannot_claim_reclaimed_storage(self):
        event = self.stopped_workload_event()
        event["what"]["bytes"] = 100
        with self.assertRaisesRegex(SchemaError, "cannot claim reclaimed bytes"):
            validate_memory_event(event)

    def stopped_workload_event(self):
        event = self.event()
        event["what"].update(
            id="dev-server-session-42", kind="process", name="Project development server",
            location="process://pid/4242/start/2026-11-21T12:00:00Z", bytes=None, completeness="unknown",
        )
        event["action"] = "Stopped"
        event["cleanup"] = {"outcome": "stopped", "operation_id": "stop-op-1"}
        return event
