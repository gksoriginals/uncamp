"""Focused behavior checks for situation-aware project guidance tools."""

from __future__ import annotations

import os
import shutil
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.guidance import get_project_guidance, record_project_guidance, record_project_outcome
from trace_runtime.session import workloads_file
from trace_runtime.workloads import list_processes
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
                "evidence": "Compose config mounts the dashboard source into the Vite service.",
                "sources": ["compose-config", "vite-docs"],
            },
            {
                "situation": "When running a dashboard natively",
                "recommendation": "Avoid unconditional polling; use the normal file watcher.",
                "scope": "Native Vite processes for the two dashboards.",
                "conditions": ["The server runs on the host outside Docker."],
                "rechecks": ["Confirm the server is not inside the compose service."],
                "evidence": "The native Vite process runs outside the compose service.",
                "sources": ["vite-config", "native-run"],
            },
        ]

    def record(self, **overrides):
        values = {
            "project_path": str(self.root), "item": self.item,
            "recommendations": self.recommendations,
            "claim": "verified",
            "agent": "codex", "session_id": "session-1",
        }
        values.update(overrides)
        return record_project_guidance(**values)

    def test_catalogue_lists_every_item_with_its_situations(self):
        written = self.record()
        other = {"id": "db-volume", "name": "Postgres volume", "kind": "docker volume",
                 "location": str(self.root / "db")}
        self.record(item=other, recommendations=self.recommendations[:1])
        result = get_project_guidance(self.root)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["items"], [])
        rows = {row["id"]: row for row in result["catalogue"]}
        self.assertEqual(set(rows), {"docker-compose", "db-volume"})
        self.assertEqual(rows["docker-compose"]["event_id"], written["event_id"])
        self.assertEqual(rows["docker-compose"]["situations"],
                         [rec["situation"] for rec in self.recommendations])
        self.assertNotIn("recommendations", rows["docker-compose"])

    def test_fetch_by_id_returns_full_recommendations_without_selecting_one(self):
        written = self.record()
        result = get_project_guidance(self.root, item_ids=["docker-compose", "unknown"])
        self.assertEqual(result["catalogue"], [])
        self.assertEqual(result["missing"], ["unknown"])
        self.assertEqual(len(result["items"]), 1)
        row = result["items"][0]
        self.assertEqual(row["event_id"], written["event_id"])
        self.assertEqual(row["recommendations"], self.recommendations)
        self.assertNotIn("summary", row)
        self.assertNotIn("context", row)

    def test_empty_project_returns_an_empty_catalogue(self):
        result = get_project_guidance(self.root)
        self.assertEqual((result["count"], result["catalogue"]), (0, []))

    def test_location_prefix_is_an_exact_path_filter(self):
        self.record()
        inside = get_project_guidance(self.root, location_prefix=str(self.root))
        self.assertEqual([row["id"] for row in inside["catalogue"]], ["docker-compose"])
        relative = get_project_guidance(self.root, location_prefix=".")
        self.assertEqual(relative["count"], 1)
        elsewhere = get_project_guidance(self.root, location_prefix=str(self.root / "other"))
        self.assertEqual(elsewhere["catalogue"], [])
        with self.assertRaises(SchemaError):
            get_project_guidance(self.root, location_prefix=" ")

    def test_revision_requires_the_current_event_id_and_preserves_event_history(self):
        first = self.record()
        revised = [dict(row, recommendation=row["recommendation"] + " Recheck live configuration.")
                   for row in self.recommendations]
        second = self.record(recommendations=revised, base_event_id=first["event_id"])
        self.assertEqual(second["revision_of"], first["event_id"])
        result = get_project_guidance(self.root, item_ids=["docker-compose"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["event_id"], second["event_id"])
        self.assertEqual(get_project_guidance(self.root)["count"], 1)
        with self.assertRaises(SchemaError):
            self.record(recommendations=self.recommendations, base_event_id=first["event_id"])

    def test_project_opt_out_and_out_of_scope_memory_path_are_rejected(self):
        (self.root / ".trace").mkdir(exist_ok=True)
        (self.root / ".trace" / "opt-out").write_text("opt-out\n")
        with self.assertRaises(SchemaError):
            get_project_guidance(self.root)

        (self.root / ".trace" / "opt-out").unlink()
        outside = self.home / "outside-memory"
        document = load_index(self.index)
        document["projects"][0]["memory_dir"] = str(outside)
        document["projects"][0]["memory_log"] = str(outside)
        self.index.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(SchemaError):
            get_project_guidance(self.root)

    def outcome(self, **overrides):
        values = {
            "project_path": str(self.root), "agent": "claude", "session_id": "session-1",
            "item": {"id": "build-output", "name": "Build output", "kind": "generated output",
                     "location": str(self.root / "build")},
            "outcome": "moved",
            "summary": "Moved the generated build output to the Trash after the release check finished; "
                       "nothing else referenced it.",
            "evidence": ["ls build -> No such file", "ls ~/.Trash/build -> present"],
            "trash_destination": str(self.home / "Trash" / "build"),
        }
        values.update(overrides)
        return record_project_outcome(**values)

    def test_moved_outcome_takes_a_long_summary_and_is_idempotent(self):
        (self.home / "Trash" / "build").mkdir(parents=True)
        first = self.outcome()
        self.assertFalse(first["already_recorded"])
        self.assertEqual(first["location"], str(self.root / "build"))
        self.assertTrue(self.outcome()["already_recorded"])

    def test_moved_outcome_is_checked_against_the_disk(self):
        with self.assertRaisesRegex(SchemaError, "does not exist"):
            self.outcome()
        (self.home / "Trash" / "build").mkdir(parents=True)
        (self.root / "build").mkdir()
        with self.assertRaisesRegex(SchemaError, "still exists"):
            self.outcome()
        with self.assertRaisesRegex(SchemaError, "evidence"):
            self.outcome(evidence=[])

    def note(self, pid, started_at, command):
        path = workloads_file(self.root, "session-1")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([{"pid": pid, "kind": "process", "started_at": started_at,
                                     "command": command}]), encoding="utf-8")

    def test_stopped_outcome_fills_identity_from_the_noted_workload(self):
        self.note(999_999, "Thu Dec  3 10:56:44 2026", "/opt/homebrew/bin/node server.js")
        receipt = self.outcome(outcome="stopped", workload_pid=999_999, trash_destination=None,
                               item={"id": "dev-server", "name": "Dev server", "kind": "node server",
                                     "location": str(self.root)})
        self.assertEqual(receipt["location"], "runtime://process/999999")
        event = [e for e in __import__("trace_runtime.memory", fromlist=["read_events"]).read_events(self.memory)
                 if e.get("event_type") == "cleanup_outcome"][0]
        self.assertEqual(event["what"]["runtime_identity"],
                         {"kind": "process", "id": "999999", "started_at": "Thu Dec  3 10:56:44 2026",
                          "executable": "/opt/homebrew/bin/node"})
        self.assertEqual(event["cleanup"]["described_location"], str(self.root))

    def test_stopped_outcome_resolves_a_path_launched_command_to_an_absolute_executable(self):
        # A command started from PATH is noted as `sleep 600`; the receipt needs the resolved executable.
        self.note(999_998, "Thu Dec  3 10:56:44 2026", "sleep 600")
        self.outcome(outcome="stopped", workload_pid=999_998, trash_destination=None,
                     item={"id": "sleeper", "name": "Sleeper", "kind": "process", "location": str(self.root)})
        event = [e for e in __import__("trace_runtime.memory", fromlist=["read_events"]).read_events(self.memory)
                 if e.get("event_type") == "cleanup_outcome"][0]
        self.assertEqual(os.path.realpath(event["what"]["runtime_identity"]["executable"]),
                         os.path.realpath(shutil.which("sleep")))

    def test_stopped_outcome_refuses_a_process_that_is_still_running(self):
        me = next(row for row in list_processes() if row.pid == os.getpid())
        self.note(me.pid, me.started_at, me.command)
        with self.assertRaisesRegex(SchemaError, "still running"):
            self.outcome(outcome="stopped", workload_pid=me.pid, trash_destination=None)

    def test_stopped_outcome_without_identity_explains_what_to_pass(self):
        with self.assertRaisesRegex(SchemaError, "workload_pid"):
            self.outcome(outcome="stopped", trash_destination=None)
        with self.assertRaisesRegex(SchemaError, "trace_note_workload"):
            self.outcome(outcome="stopped", trash_destination=None, workload_pid=424242)


if __name__ == "__main__":
    unittest.main()
