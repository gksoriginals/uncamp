"""Black-box stdio MCP checks; install mcp-requirements.txt to run."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

try:
    from mcp import Client, StdioServerParameters
except ImportError:
    Client = None
    StdioServerParameters = None

from trace_runtime.project_root import upsert_project


@unittest.skipIf(Client is None, "install cli/trace_runtime/mcp-requirements.txt for MCP protocol checks")
class MCPServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.trace_home = self.base / "trace-home"
        self.trace_home.mkdir()
        self.memory = self.root / ".trace" / "memory"
        self.index = self.trace_home / "index.md"
        upsert_project(self.index, project_id="mcp-fixture", memory_dir=self.memory,
                       display_name="MCP fixture", roots=[str(self.root)])
        self.project_source = Path(__file__).resolve().parents[2]

    def client(self):
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "trace_runtime.mcp_server"],
            env={
                "TRACE_HOME": str(self.trace_home),
                "PYTHONPATH": str(self.project_source),
            },
        )
        return Client(server)

    def test_discovery_retrieval_and_no_match_over_stdio(self):
        async def run():
            async with self.client() as client:
                listed = await client.list_tools()
                self.assertEqual({tool.name for tool in listed.tools}, {
                    "trace_get_project_status", "trace_get_session_status", "trace_note_workload",
                    "trace_get_project_preferences",
                    "trace_update_project_preferences", "trace_review_project",
                    "trace_get_project_insights", "trace_record_setup_change",
                    "trace_get_project_guidance", "trace_record_project_guidance",
                    "trace_record_verified_outcome",
                })
                (self.root / ".trace").mkdir(exist_ok=True)
                (self.root / ".trace" / "preferences.json").write_text(
                    '{"schema_version":1,"configured":true,"mode":"default"}\n', encoding="utf-8")
                status = await client.call_tool("trace_get_project_status", {"project_path": str(self.root)})
                self.assertFalse(status.is_error, status.content)
                self.assertEqual(status.structured_content["mode"], "default")
                workload = await client.call_tool("trace_note_workload", {
                    "project_path": str(self.root), "session_id": "mcp-workload-test", "pid": os.getpid(),
                    "kind": "test-process",
                })
                self.assertFalse(workload.is_error, workload.content)
                self.assertIn(os.getpid(), [row["pid"] for row in workload.structured_content["workloads"]])
                session = await client.call_tool("trace_get_session_status", {
                    "project_path": str(self.root), "session_id": workload.structured_content["session_id"],
                })
                self.assertFalse(session.is_error, session.content)
                self.assertEqual(session.structured_content["session_id"], workload.structured_content["session_id"])
                preferences = await client.call_tool("trace_update_project_preferences", {
                    "project_path": str(self.root), "update": {"mode": "record_only", "keep_workload_kind": "vite"}
                })
                self.assertFalse(preferences.is_error, preferences.content)
                self.assertEqual(preferences.structured_content["preferences"]["mode"], "record_only")
                insights = await client.call_tool("trace_get_project_insights", {"project_path": str(self.root)})
                self.assertFalse(insights.is_error, insights.content)
                review = await client.call_tool("trace_review_project", {"project_path": str(self.root), "drain_cues": False})
                self.assertFalse(review.is_error, review.content)
                cue = await client.call_tool("trace_record_setup_change", {
                    "project_path": str(self.root), "changed_path": "compose.yaml", "host": "test", "session_id": "s1"
                })
                self.assertFalse(cue.is_error, cue.content)
                self.assertTrue(cue.structured_content["queued"])
                result = await client.call_tool("trace_get_project_guidance", {
                    "project_path": str(self.root),
                    "query": "Docker Compose polling bind mount",
                })
                self.assertFalse(result.is_error)
                self.assertTrue(result.structured_content["no_match"])
                self.assertIn("candidate", result.structured_content["selection_note"])

                missing = await client.call_tool("trace_get_project_guidance", {
                    "project_path": str(self.root),
                    "query": "unrelated certificate rotation",
                })
                self.assertFalse(missing.is_error)
                self.assertEqual(missing.structured_content["results"], [])
        asyncio.run(run())

    def test_record_and_compare_and_swap_revision_through_tool_calls(self):
        async def run():
            async with self.client() as client:
                record = await client.call_tool("trace_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "summary": "Check whether Docker or native mode is active.",
                    "context": "The two run modes need different watcher settings.",
                    "recommendations": [{
                        "situation": "Dashboards run in Docker with bind mounts",
                        "recommendation": "Enable polling for reliable file-change events.",
                        "scope": "This project's compose development services.",
                        "conditions": ["The service runs Vite inside Docker."],
                        "rechecks": ["Confirm the service still uses a bind mount."],
                        "evidence_ids": ["compose-file", "vite-docs"],
                    }, {
                        "situation": "Dashboards run natively on the host",
                        "recommendation": "Use the normal file watcher without forced polling.",
                        "scope": "Native Vite processes for these dashboards.",
                        "conditions": ["The server runs outside Docker."],
                        "rechecks": ["Confirm the active process is native."],
                        "evidence_ids": ["vite-config", "native-run"],
                    }],
                    "evidence_ids": ["compose-file", "vite-docs"],
                    "claim": "verified",
                    "can_go_when": "The active run mode is known.",
                    "agent": "codex", "session_id": "eval-session",
                    "decision_reasoning": "Project configuration confirms Docker bind mounts.",
                })
                self.assertFalse(record.is_error, record.content)
                event_id = record.structured_content["event_id"]

                found = await client.call_tool("trace_get_project_guidance", {
                    "project_path": str(self.root), "query": "Docker Vite polling",
                })
                row = found.structured_content["results"][0]
                self.assertEqual(row["event_id"], event_id)
                self.assertEqual(len(row["recommendations"]), 2)
                self.assertEqual({recommendation["situation"] for recommendation in row["recommendations"]}, {
                    "Dashboards run in Docker with bind mounts",
                    "Dashboards run natively on the host",
                })

                revision = await client.call_tool("trace_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "summary": "Check the active run mode before changing watcher settings.",
                    "context": "The project uses both Docker and native runs.",
                    "recommendations": row["recommendations"],
                    "evidence_ids": ["compose-file", "vite-docs"],
                    "claim": "verified", "can_go_when": "The active run mode is known.",
                    "agent": "codex", "session_id": "eval-session",
                    "decision_reasoning": "Both project run modes were verified.",
                    "base_event_id": event_id,
                })
                self.assertFalse(revision.is_error, revision.content)
                self.assertEqual(revision.structured_content["revision_of"], event_id)

                stale = await client.call_tool("trace_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "summary": "Stale edit", "context": "Should fail.",
                    "recommendations": row["recommendations"],
                    "evidence_ids": ["compose-file"], "claim": "verified",
                    "can_go_when": "Never", "agent": "codex", "session_id": "eval-session",
                    "decision_reasoning": "Stale input.", "base_event_id": event_id,
                })
                self.assertTrue(stale.is_error)
                self.assertIn("guidance changed since it was read", stale.content[0].text)

                receipt_args = {
                    "project_path": str(self.root),
                    "item": {
                        "id": "generated-cache", "name": "Generated cache", "kind": "Build output",
                        "location": str(self.root / "build" / "AppChecks"),
                    },
                    "summary": "Trash move",
                    "context": "The acceptance check had finished and no consumer remained.",
                    "cleanup": {
                        "operation_id": "eval-trash-move-1", "outcome": "moved",
                        "trash_destination": "/Users/test/.Trash/AppChecks",
                    },
                    "evidence_ids": ["check-script", "process-recheck"],
                    "can_go_when": "A later check recreates the output.",
                    "agent": "codex", "session_id": "eval-session",
                }
                outcome = await client.call_tool("trace_record_verified_outcome", receipt_args)
                self.assertFalse(outcome.is_error, outcome.content)
                self.assertFalse(outcome.structured_content["already_recorded"])
                retry = await client.call_tool("trace_record_verified_outcome", receipt_args)
                self.assertFalse(retry.is_error, retry.content)
                self.assertTrue(retry.structured_content["already_recorded"])
                self.assertEqual(retry.structured_content["event_id"], outcome.structured_content["event_id"])
                self.assertFalse((self.root / "build" / "AppChecks").exists())
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
