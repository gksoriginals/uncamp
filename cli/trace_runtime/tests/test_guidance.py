"""Focused behavior checks for situation-aware project guidance tools."""

from __future__ import annotations

import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.guidance import get_project_guidance, record_project_guidance
from trace_runtime.project_root import load_index, upsert_project
from trace_runtime.core import SchemaError


class GuidanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.root = self.home / "project"
        self.root.mkdir()
        self.index = self.home / ".trace" / "index.md"
        self.memory = self.root / ".trace" / "memory"
        upsert_project(self.index, project_id="project-1", memory_dir=self.memory,
                       display_name="Project", roots=[str(self.root)])
        self.env = patch.dict(os.environ, {"TRACE_HOME": str(self.home / ".trace")})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.item = {
            "id": "docker-compose",
            "name": "Docker Compose configuration",
            "kind": "Development setup",
            "location": str(self.root / "compose.yaml"),
        }
        self.recommendations = [
            {
                "situation": "When running dashboards in Docker with bind mounts",
                "recommendation": "Enable polling for reliable bind-mount change detection.",
                "scope": "The Docker compose development environment.",
                "conditions": ["Vite runs inside the compose container."],
                "rechecks": ["Confirm the service still uses a bind mount."],
                "evidence_ids": ["compose-config", "vite-docs"],
            },
            {
                "situation": "When running a dashboard natively",
                "recommendation": "Avoid unconditional polling; use the normal file watcher.",
                "scope": "Native Vite processes for the two dashboards.",
                "conditions": ["The server runs on the host outside Docker."],
                "rechecks": ["Confirm the server is not inside the compose service."],
                "evidence_ids": ["vite-config", "native-run"],
            },
        ]

    def record(self, **overrides):
        values = {
            "project_path": str(self.root), "item": self.item,
            "summary": "Check runtime situation before changing watcher behavior.",
            "context": "Docker and native development have different watcher needs.",
            "recommendations": self.recommendations,
            "evidence_ids": ["compose-config", "vite-config", "vite-docs"],
            "claim": "verified", "can_go_when": "Recheck the active runtime mode.",
            "agent": "codex", "session_id": "session-1",
            "decision_reasoning": "The evidence distinguishes container and host behavior.",
        }
        values.update(overrides)
        return record_project_guidance(**values)

    def test_retrieval_returns_candidate_recommendations_without_selecting_one(self):
        written = self.record()
        result = get_project_guidance(self.root, "Docker compose bind mount polling")
        self.assertFalse(result["no_match"])
        self.assertEqual(len(result["results"]), 1)
        row = result["results"][0]
        self.assertEqual(row["event_id"], written["event_id"])
        self.assertEqual(row["recommendations"], self.recommendations)
        self.assertIn("candidate", result["selection_note"])

    def test_no_match_is_explicit_and_does_not_block_project_reasoning(self):
        self.record()
        result = get_project_guidance(self.root, "Kubernetes ingress certificate rotation")
        self.assertTrue(result["no_match"])
        self.assertEqual(result["results"], [])

    def test_revision_requires_the_current_event_id_and_preserves_event_history(self):
        first = self.record()
        revised = [dict(row, recommendation=row["recommendation"] + " Recheck live configuration.")
                   for row in self.recommendations]
        second = self.record(recommendations=revised, base_event_id=first["event_id"])
        self.assertEqual(second["revision_of"], first["event_id"])
        result = get_project_guidance(self.root, "dashboard Docker native watcher")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["event_id"], second["event_id"])
        with self.assertRaises(SchemaError):
            self.record(recommendations=self.recommendations, base_event_id=first["event_id"])

    def test_project_opt_out_and_out_of_scope_memory_path_are_rejected(self):
        (self.root / ".trace").mkdir(exist_ok=True)
        (self.root / ".trace" / "opt-out").write_text("opt-out\n")
        with self.assertRaises(SchemaError):
            get_project_guidance(self.root, "Docker")

        (self.root / ".trace" / "opt-out").unlink()
        outside = self.home / "outside-memory"
        document = load_index(self.index)
        document["projects"][0]["memory_dir"] = str(outside)
        document["projects"][0]["memory_log"] = str(outside)
        self.index.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(SchemaError):
            get_project_guidance(self.root, "Docker")


if __name__ == "__main__":
    unittest.main()
