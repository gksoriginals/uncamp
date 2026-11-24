"""Task-scoped system readings are structured, evidence-backed and non-live."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.core import event_to_frontmatter, frontmatter_to_event, dump_frontmatter, load_frontmatter
from trace_runtime.core import SchemaError, validate_memory_event


class ResourceObservationTests(unittest.TestCase):
    def event(self):
        return {
            "schema_version": 1,
            "event_id": "resource-observation-1",
            "event_type": "resource_observation",
            "action": "Observed",
            "what": {
                "id": "build-observation-1", "name": "Build resource observation",
                "kind": "resource observation", "location": "/fixture/project",
                "bytes": None, "completeness": "unknown",
            },
            "why": "Measured during one project build with a host-native tool; not an idle baseline.",
            "claim": "observed",
            "agent": {"harness": "codex", "session_id": "session-1"},
            "project": {"id": "project-1"},
            "created": {"at": "2026-11-21T12:00:00Z", "source": "observed"},
            "can_go_when": "Keep as evidence; newer task readings can supersede it in the summary.",
            "evidence_ids": ["host-measurement-1"],
            "correction_of": None,
            "resource_observation": {
                "scope": "One Release build during compilation",
                "observed_at": "2026-11-21T12:00:00Z",
                "source": "host-native measurement tool",
                "attribution": "host",
                "readings": [
                    {"dimension": "cpu", "name": "Average utilization", "value": 34.2,
                     "unit": "%", "qualifier": "average"},
                    {"dimension": "battery", "name": "Power draw", "value": 8.1, "unit": "W"},
                ],
            },
        }

    def test_observation_survives_memory_markdown_round_trip(self):
        event = self.event()
        validate_memory_event(event)
        meta, body = event_to_frontmatter(event)
        decoded_meta, decoded_body = load_frontmatter(dump_frontmatter(meta, body))
        self.assertEqual(frontmatter_to_event(decoded_meta, decoded_body)["resource_observation"],
                         event["resource_observation"])

    def test_observation_requires_scope_source_and_readings(self):
        event = self.event()
        del event["resource_observation"]["scope"]
        with self.assertRaisesRegex(SchemaError, "scope"):
            validate_memory_event(event)
        event = self.event()
        event["resource_observation"]["readings"] = []
        with self.assertRaisesRegex(SchemaError, "must not be empty"):
            validate_memory_event(event)

    def test_only_supported_finite_numeric_readings_are_accepted(self):
        event = self.event()
        event["resource_observation"]["readings"][0]["dimension"] = "network"
        with self.assertRaisesRegex(SchemaError, "dimension is invalid"):
            validate_memory_event(event)
        event = self.event()
        event["resource_observation"]["readings"][0]["value"] = float("nan")
        with self.assertRaisesRegex(SchemaError, "must be finite"):
            validate_memory_event(event)

    def test_observation_shape_is_rejected_on_other_event_types(self):
        event = self.event()
        event["event_type"] = "setup_change"
        with self.assertRaisesRegex(SchemaError, "belongs to resource_observation"):
            validate_memory_event(event)

    def test_observation_attribution_is_explicit_and_validated(self):
        event = self.event()
        event["resource_observation"]["attribution"] = "project_process"
        validate_memory_event(event)
        event["resource_observation"]["attribution"] = "probably_this_project"
        with self.assertRaisesRegex(SchemaError, "attribution must be"):
            validate_memory_event(event)

