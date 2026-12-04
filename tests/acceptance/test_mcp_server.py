"""Black-box stdio MCP checks against the uncamp server (`uncamp mcp`); needs the Python `mcp` client (pip install mcp)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent)); import fake_host_tools  # noqa: E402,F401  (fake claude/codex on PATH)

try:
    from mcp import Client, StdioServerParameters
except ImportError:
    Client = None
    StdioServerParameters = None



def uncamp_command() -> list[str]:
    """The uncamp CLI under test: UNCAMP_CLI overrides, else the built dist/cli.js."""
    override = os.environ.get("UNCAMP_CLI")
    return override.split() if override else ["node", str(REPO / "dist" / "cli.js")]


def register_project(home: Path, root: Path) -> None:
    """Register a project in the uncamp index the way setup does, through the CLI."""
    subprocess.run([*uncamp_command(), "project", "register", str(root)], check=True,
                   env={**os.environ, "HOME": str(home), "UNCAMP_HOME": str(home)}, stdout=subprocess.DEVNULL)


@unittest.skipIf(Client is None, "pip install mcp for the black-box MCP protocol checks")
class MCPServerTests(unittest.TestCase):
    def setUp(self):
        build = REPO / "build"
        build.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=build, prefix="mcp-fixture-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True)
        (self.root / ".uncamp").mkdir()
        (self.root / ".uncamp" / "preferences.json").write_text(
            '{"schema_version":1,"configured":true,"mode":"default"}\n', encoding="utf-8")
        self.uncamp_home = self.base / "uncamp-home"
        self.uncamp_home.mkdir()
        self.memory = self.root / ".uncamp" / "memory"
        self.index = self.uncamp_home / "index.md"  # written by `uncamp project register`
        register_project(self.uncamp_home, self.root)
        self.fake_bin = self.base / "bin"
        self.fake_bin.mkdir()
        self.fake_trash = self.base / "trash"
        fake_swift = self.fake_bin / "swift"
        fake_swift.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, shutil, sys\n"
            f"target = pathlib.Path({str(self.fake_trash)!r}) / pathlib.Path(sys.argv[2]).name\n"
            "target.parent.mkdir(parents=True, exist_ok=True)\n"
            "shutil.move(sys.argv[2], target)\n"
            "print(target)\n",
            encoding="utf-8",
        )
        fake_swift.chmod(0o755)

    def client(self):
        env = {
            "HOME": str(self.uncamp_home),
            "UNCAMP_HOME": str(self.uncamp_home),
            "PATH": f"{self.fake_bin}:{os.environ.get('PATH', '')}",
        }
        if sys.platform != "darwin":
            # No macOS Trash on Linux CI: use the eval Trash folder instead.
            env["UNCAMP_TRASH_ROOT"] = str(self.base / "eval-trash")
        command = uncamp_command()
        server = StdioServerParameters(command=command[0], args=[*command[1:], "mcp"], env=env)
        return Client(server)

    def test_discovery_and_empty_catalogue_over_stdio(self):
        async def run():
            async with self.client() as client:
                listed = await client.list_tools()
                self.assertEqual({tool.name for tool in listed.tools}, {
                    "uncamp_get_project_status", "uncamp_get_session_status", "uncamp_note_workload", "uncamp_finish_session",
                    "uncamp_record_resource_decision",
                    "uncamp_get_project_preferences",
                    "uncamp_update_project_preferences", "uncamp_review_project",
                    "uncamp_stop_workload", "uncamp_move_to_trash",
                    "uncamp_get_project_guidance", "uncamp_record_project_guidance",
                    "uncamp_record_verified_outcome",
                    "uncamp_setup_project", "uncamp_remove_project", "uncamp_clear_project_memory",
                    "uncamp_list_memory", "uncamp_view_memory", "uncamp_edit_memory", "uncamp_delete_memory",
                })
                (self.root / ".uncamp").mkdir(exist_ok=True)
                (self.root / ".uncamp" / "preferences.json").write_text(
                    '{"schema_version":1,"configured":true,"mode":"default"}\n', encoding="utf-8")
                status = await client.call_tool("uncamp_get_project_status", {"project_path": str(self.root)})
                self.assertFalse(status.is_error, status.content)
                self.assertEqual(status.structured_content["mode"], "default")
                workload = await client.call_tool("uncamp_note_workload", {
                    "project_path": str(self.root), "session_id": "mcp-workload-test", "pid": os.getpid(),
                    "kind": "test-process",
                })
                self.assertFalse(workload.is_error, workload.content)
                self.assertIn(os.getpid(), [row["pid"] for row in workload.structured_content["workloads"]])
                session = await client.call_tool("uncamp_get_session_status", {
                    "project_path": str(self.root), "session_id": workload.structured_content["session_id"],
                })
                self.assertFalse(session.is_error, session.content)
                self.assertEqual(session.structured_content["session_id"], workload.structured_content["session_id"])
                preferences = await client.call_tool("uncamp_update_project_preferences", {
                    "project_path": str(self.root), "update": {"mode": "record_only"}
                })
                self.assertFalse(preferences.is_error, preferences.content)
                self.assertEqual(preferences.structured_content["preferences"]["mode"], "record_only")
                review = await client.call_tool("uncamp_review_project", {"project_path": str(self.root)})
                self.assertFalse(review.is_error, review.content)
                self.assertEqual(review.structured_content["mode"], "record_only")
                result = await client.call_tool("uncamp_get_project_guidance", {
                    "project_path": str(self.root),
                })
                self.assertFalse(result.is_error)
                self.assertEqual(result.structured_content["count"], 0)
                self.assertEqual(result.structured_content["catalogue"], [])

                missing = await client.call_tool("uncamp_get_project_guidance", {
                    "project_path": str(self.root), "item_ids": ["not-recorded"],
                })
                self.assertFalse(missing.is_error)
                self.assertEqual(missing.structured_content["missing"], ["not-recorded"])
        asyncio.run(run())

    def test_finishing_records_the_end_without_signaling_workloads(self):
        async def run():
            # Different arguments make them different resources; identical ones would match each other's memory.
            children = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", name],
                                         cwd=self.root) for name in ("alpha", "beta", "gamma")]
            try:
                async with self.client() as client:
                    args = {"project_path": str(self.root)}
                    for child in children:
                        note = await client.call_tool("uncamp_note_workload", {**args, "pid": child.pid, "reason": "test"})
                        self.assertFalse(note.is_error, note.content)
                    # Keeps live in project memory, not on the workload note.
                    self.assertTrue(all("keep" not in row for row in note.structured_content["workloads"]))
                    stopped = children[2]
                    stopped.terminate()
                    stopped.wait(timeout=5)
                    receipt = await client.call_tool("uncamp_record_verified_outcome", {
                        **args, "session_id": note.structured_content["session_id"], "agent": "test",
                        "item": {"id": "preview", "name": "Preview", "kind": "preview",
                                 "location": f"runtime://process/{stopped.pid}"},
                        "outcome": "stopped", "summary": "Stopped the preview using native process controls",
                        "evidence": ["wait confirmed the preview exited"], "workload_pid": stopped.pid,
                    })
                    self.assertFalse(receipt.is_error, receipt.content)
                    refused = await client.call_tool("uncamp_finish_session", args)
                    self.assertTrue(refused.is_error)
                    text = refused.content[0].text
                    self.assertIn("uncamp_record_resource_decision", text)
                    for child in children:
                        self.assertIn(str(child.pid), text)
                    decide = lambda pid, decision, **extra: client.call_tool("uncamp_record_resource_decision", {
                        **args, "pid": pid, "decision": decision, "agent": "test", **extra})
                    stop_one = await decide(children[0].pid, "stop", resource="test sleeper",
                                            reason="started only for this check", sources=["observed: started by this test"])
                    self.assertFalse(stop_one.is_error, stop_one.content)
                    self.assertEqual(stop_one.structured_content["undecided"], sorted([children[1].pid, stopped.pid]))
                    unasked = await decide(children[1].pid, "keep", resource="second sleeper",
                                           reason="seems useful", sources=["observed: it serves"])
                    self.assertTrue(unasked.is_error)
                    self.assertIn("user:", unasked.content[0].text)
                    kept = await decide(children[1].pid, "keep", resource="second sleeper",
                                        reason="the user asked to keep it", sources=["user: leave it running"])
                    self.assertFalse(kept.is_error, kept.content)
                    reused = await decide(stopped.pid, "stop", memory_event_id=stop_one.structured_content["event_id"])
                    self.assertFalse(reused.is_error, reused.content)
                    self.assertEqual(reused.structured_content["undecided"], [])
                    bad_reuse = await decide(stopped.pid, "keep", memory_event_id=stop_one.structured_content["event_id"])
                    self.assertTrue(bad_reuse.is_error)  # that entry has no user source
                    # A correction revises the same memory entry.
                    corrected = await decide(children[0].pid, "keep", resource="test sleeper",
                                             reason="the user changed their mind", sources=["user: keep it next time"])
                    self.assertFalse(corrected.is_error, corrected.content)
                    stop_again = await decide(children[0].pid, "stop", resource="test sleeper",
                                              reason="back to stopping", sources=["user: no, stop it after all"])
                    self.assertFalse(stop_again.is_error, stop_again.content)
                    guidance = await client.call_tool("uncamp_get_project_guidance", {"project_path": str(self.root)})
                    ids = [row["id"] for row in guidance.structured_content["catalogue"]]
                    self.assertEqual(sorted(ids), ["resource:second-sleeper", "resource:test-sleeper"])
                    first = await client.call_tool("uncamp_finish_session", args)
                    self.assertFalse(first.is_error, first.content)
                    session = first.structured_content["session"]
                    self.assertTrue(session["ended_at"])
                    running = {row["pid"]: row["running"] for row in session["workloads"]}
                    self.assertEqual(running, {children[0].pid: True, children[1].pid: True, stopped.pid: False})
                    second = await client.call_tool("uncamp_finish_session", args)
                    self.assertFalse(second.is_error, second.content)
                    self.assertEqual(first.structured_content["session"]["ended_at"],
                                     second.structured_content["session"]["ended_at"])
                    self.assertTrue(all(child.poll() is None for child in children[:2]))
                    self.assertEqual(sorted(first.structured_content["still_running"]),
                                     sorted(child.pid for child in children[:2]))
                    self.assertIn("uncamp_stop_workload", first.structured_content["reminder"])
                    self.assertIn(str(children[0].pid), first.structured_content["reminder"])
                    self.assertNotIn(str(children[1].pid), first.structured_content["reminder"])
                    # Stopping still works after the record is closed.
                    late = await client.call_tool("uncamp_stop_workload", {**args, "pid": children[0].pid,
                                                                          "grace_seconds": 2})
                    self.assertFalse(late.is_error, late.content)
                    self.assertTrue(late.structured_content["gone"])
            finally:
                for child in children:
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)

        asyncio.run(run())

    def test_stop_workload_stops_only_a_noted_process_with_a_matching_identity(self):
        async def run():
            noted = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=self.root,
                                     start_new_session=True)
            stranger = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=self.root,
                                        start_new_session=True)
            try:
                async with self.client() as client:
                    args = {"project_path": str(self.root), "session_id": "stop-test"}
                    note = await client.call_tool("uncamp_note_workload", {**args, "pid": noted.pid, "reason": "preview"})
                    self.assertFalse(note.is_error, note.content)
                    refused = await client.call_tool("uncamp_stop_workload", {**args, "pid": stranger.pid})
                    self.assertTrue(refused.is_error)
                    result = await client.call_tool("uncamp_stop_workload", {**args, "pid": noted.pid, "grace_seconds": 2})
                    self.assertFalse(result.is_error, result.content)
                    self.assertTrue(result.structured_content["gone"])
                    noted.wait(timeout=5)
                    self.assertIsNone(stranger.poll())
                    again = await client.call_tool("uncamp_stop_workload", {**args, "pid": noted.pid})
                    self.assertFalse(again.is_error, again.content)
                    self.assertFalse(again.structured_content["stopped"])
            finally:
                for child in (noted, stranger):
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)

        asyncio.run(run())

    def test_move_to_trash_needs_approval_and_respects_record_only_and_git(self):
        async def run():
            (self.root / "dist").mkdir()
            (self.root / "dist" / "out.js").write_text("built\n", encoding="utf-8")
            (self.root / "tracked.txt").write_text("tracked\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(self.root), "add", "tracked.txt"], check=True)
            async with self.client() as client:
                args = {"project_path": str(self.root)}
                unapproved = await client.call_tool("uncamp_move_to_trash", {**args, "path": "dist"})
                self.assertTrue(unapproved.is_error)
                outside = await client.call_tool("uncamp_move_to_trash", {**args, "path": str(self.base / "bin"),
                                                                       "user_approval": "yes"})
                self.assertTrue(outside.is_error)
                tracked = await client.call_tool("uncamp_move_to_trash", {**args, "path": "tracked.txt",
                                                                       "user_approval": "yes, trash it"})
                self.assertTrue(tracked.is_error)
                state = await client.call_tool("uncamp_move_to_trash", {**args, "path": ".uncamp/preferences.json",
                                                                     "user_approval": "yes"})
                self.assertTrue(state.is_error)
                await client.call_tool("uncamp_update_project_preferences", {**args, "update": {"mode": "record_only"}})
                preview = await client.call_tool("uncamp_move_to_trash", {**args, "path": "dist", "user_approval": "yes"})
                self.assertFalse(preview.is_error, preview.content)
                self.assertEqual(preview.structured_content["status"], "would_retire")
                self.assertTrue((self.root / "dist").exists())
                await client.call_tool("uncamp_update_project_preferences", {**args, "update": {"mode": "default"}})
                stale = await client.call_tool("uncamp_move_to_trash", {**args, "path": "dist", "user_approval": "yes",
                                                                     "expected_fingerprint": "stale"})
                self.assertTrue(stale.is_error)
                moved = await client.call_tool("uncamp_move_to_trash", {**args, "path": "dist",
                                                                     "user_approval": "yes, remove dist"})
                self.assertFalse(moved.is_error, moved.content)
                self.assertEqual(moved.structured_content["status"], "moved_to_trash")
                self.assertFalse((self.root / "dist").exists())
                self.assertTrue(Path(moved.structured_content["trash_destination"]).exists())

        asyncio.run(run())

    def test_project_setup_clear_and_remove_via_mcp(self):
        async def run():
            async with self.client() as client:
                setup = await client.call_tool("uncamp_setup_project", {
                    "project_path": str(self.root), "agent": "codex", "mode": "local",
                })
                self.assertFalse(setup.is_error, setup.content)
                self.assertEqual(setup.structured_content["status"], "configured")
                self.assertTrue((self.root / "AGENTS.local.md").is_file())
                self.assertFalse((self.root / ".codex/hooks.json").exists())
                self.assertTrue((self.root / ".uncamp" / "preferences.json").is_file())

                added_cursor = await client.call_tool("uncamp_setup_project", {
                    "project_path": str(self.root), "agent": "cursor", "mode": "local",
                })
                self.assertFalse(added_cursor.is_error, added_cursor.content)
                preferences = json.loads((self.root / ".uncamp" / "preferences.json").read_text(encoding="utf-8"))
                self.assertEqual(preferences["agents"], ["codex", "cursor"])
                self.assertTrue((self.root / ".cursor/rules/uncamp.mdc").is_file())

                memory = self.root / ".uncamp" / "memory"
                memory.mkdir(parents=True, exist_ok=True)
                (memory / "events.jsonl").write_text('{"type":"fixture"}\n', encoding="utf-8")
                if sys.platform == "darwin":
                    cleared = await client.call_tool("uncamp_clear_project_memory", {"project_path": str(self.root)})
                    self.assertFalse(cleared.is_error, cleared.content)
                    self.assertEqual(cleared.structured_content["status"], "moved_to_trash")
                    self.assertFalse(memory.exists())
                    self.assertTrue((self.fake_trash / "memory" / "events.jsonl").is_file())
                    self.assertTrue((self.root / ".uncamp" / "preferences.json").is_file())

                memory.mkdir(parents=True, exist_ok=True)
                (memory / "events.jsonl").write_text("retained\n", encoding="utf-8")
                sessions = self.root / ".uncamp" / "sessions"
                sessions.mkdir(parents=True, exist_ok=True)
                (sessions / "fixture.json").write_text("{}\n", encoding="utf-8")
                removed = await client.call_tool("uncamp_remove_project", {"project_path": str(self.root)})
                self.assertFalse(removed.is_error, removed.content)
                self.assertEqual(removed.structured_content["status"], "removed")
                self.assertTrue((memory / "events.jsonl").is_file())
                self.assertTrue((sessions / "fixture.json").is_file())
                self.assertFalse((self.root / "AGENTS.local.md").exists())
                self.assertFalse((self.root / ".codex" / "hooks.json").exists())

                for host in ("cursor", "claude"):
                    project = self.base / f"project-{host}"
                    project.mkdir()
                    subprocess.run(["git", "init", "--quiet", str(project)], check=True)
                    configured = await client.call_tool("uncamp_setup_project", {
                        "project_path": str(project), "agent": host, "mode": "local",
                    })
                    self.assertFalse(configured.is_error, configured.content)
                    expected_rule = project / (".cursor/rules/uncamp.mdc" if host == "cursor" else "CLAUDE.local.md")
                    self.assertTrue(expected_rule.is_file(), f"{host} project rule installed")
                    disconnected = await client.call_tool("uncamp_remove_project", {"project_path": str(project)})
                    self.assertFalse(disconnected.is_error, disconnected.content)
                    self.assertTrue(
                        not expected_rule.exists()
                        or "uncamp-rule:start" not in expected_rule.read_text(encoding="utf-8"),
                        f"{host} project rule removed",
                    )
        asyncio.run(run())

    def test_record_and_compare_and_swap_revision_through_tool_calls(self):
        async def run():
            async with self.client() as client:
                record = await client.call_tool("uncamp_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "recommendations": [{
                        "situation": "Dashboards run in Docker with bind mounts",
                        "recommendation": "Enable polling for reliable file-change events.",
                        "scope": "This project's compose development services.",
                        "conditions": ["The service runs Vite inside Docker."],
                        "rechecks": ["Confirm the service still uses a bind mount."],
                        "evidence": "Compose defines the source bind mount for the Vite service.",
                        "sources": ["compose-file", "vite-docs"],
                    }, {
                        "situation": "Dashboards run natively on the host",
                        "recommendation": "Use the normal file watcher without forced polling.",
                        "scope": "Native Vite processes for these dashboards.",
                        "conditions": ["The server runs outside Docker."],
                        "rechecks": ["Confirm the active process is native."],
                        "evidence": "The host process is running outside the container.",
                        "sources": ["vite-config", "native-run"],
                    }],
                    "claim": "verified",
                    "agent": "codex", "session_id": "eval-session",
                })
                self.assertFalse(record.is_error, record.content)
                event_id = record.structured_content["event_id"]

                catalogue = await client.call_tool("uncamp_get_project_guidance", {
                    "project_path": str(self.root),
                })
                self.assertEqual([row["id"] for row in catalogue.structured_content["catalogue"]],
                                 [record.structured_content["item_id"]])
                found = await client.call_tool("uncamp_get_project_guidance", {
                    "project_path": str(self.root), "item_ids": [record.structured_content["item_id"]],
                })
                row = found.structured_content["items"][0]
                self.assertEqual(row["event_id"], event_id)
                self.assertEqual(len(row["recommendations"]), 2)
                self.assertEqual({recommendation["situation"] for recommendation in row["recommendations"]}, {
                    "Dashboards run in Docker with bind mounts",
                    "Dashboards run natively on the host",
                })

                revision = await client.call_tool("uncamp_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "recommendations": row["recommendations"],
                    "claim": "verified",
                    "agent": "codex", "session_id": "eval-session",
                    "base_event_id": event_id,
                })
                self.assertFalse(revision.is_error, revision.content)
                self.assertEqual(revision.structured_content["revision_of"], event_id)

                stale = await client.call_tool("uncamp_record_project_guidance", {
                    "project_path": str(self.root),
                    "item": {
                        "id": "docker", "name": "Docker Compose", "kind": "Development setup",
                        "location": str(self.root / "compose.yaml"),
                    },
                    "recommendations": row["recommendations"],
                    "claim": "verified", "agent": "codex", "session_id": "eval-session",
                    "base_event_id": event_id,
                })
                self.assertTrue(stale.is_error)
                self.assertIn("guidance changed since it was read", stale.content[0].text)

                trash = self.root / "trash" / "AppChecks"
                trash.mkdir(parents=True)
                receipt_args = {
                    "project_path": str(self.root),
                    "item": {
                        "id": "generated-cache", "name": "Generated cache", "kind": "Build output",
                        "location": str(self.root / "build" / "AppChecks"),
                    },
                    "outcome": "moved",
                    "summary": "Moved the generated AppChecks output to the Trash; the acceptance check had finished and no consumer remained.",
                    "evidence": ["check-script exited 0", "no process holds build/AppChecks"],
                    "trash_destination": str(trash),
                    "can_go_when": "A later check recreates the output.",
                    "agent": "codex", "session_id": "eval-session",
                }
                outcome = await client.call_tool("uncamp_record_verified_outcome", receipt_args)
                self.assertFalse(outcome.is_error, outcome.content)
                self.assertFalse(outcome.structured_content["already_recorded"])
                retry = await client.call_tool("uncamp_record_verified_outcome", receipt_args)
                self.assertFalse(retry.is_error, retry.content)
                self.assertTrue(retry.structured_content["already_recorded"])
                self.assertEqual(retry.structured_content["event_id"], outcome.structured_content["event_id"])
                self.assertFalse((self.root / "build" / "AppChecks").exists())
        asyncio.run(run())

    def test_saved_memory_is_returned_followed_and_protected(self):
        async def run():
            def spawn():
                return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=self.root)
            children = []
            try:
                async with self.client() as client:
                    args = {"project_path": str(self.root)}
                    note = lambda child, session: client.call_tool("uncamp_note_workload", {
                        **args, "pid": child.pid, "session_id": session, "kind": "dev server", "reason": "test"})
                    decide = lambda child, session, decision, **extra: client.call_tool("uncamp_record_resource_decision", {
                        **args, "pid": child.pid, "session_id": session, "decision": decision, "agent": "test", **extra})
                    # Session one: nothing saved yet; the user asks for a keep and it is recorded.
                    first = spawn(); children.append(first)
                    receipt = await note(first, "one")
                    self.assertEqual(receipt.structured_content["saved_memory"], [])
                    saved = await decide(first, "one", "keep", resource="test dev server",
                                         reason="the user always wants it kept", sources=["user: always leave the dev server running"])
                    self.assertFalse(saved.is_error, saved.content)
                    first.terminate(); first.wait(timeout=5)
                    # Session two: the same resource is recognised and the saved entry is returned.
                    second = spawn(); children.append(second)
                    receipt = await note(second, "two")
                    rows = receipt.structured_content["saved_memory"]
                    self.assertEqual(len(rows), 1)
                    self.assertEqual((rows[0]["decision"], rows[0]["user_confirmed"]), ("keep", True))
                    self.assertEqual(rows[0]["memory_event_id"], saved.structured_content["event_id"])
                    self.assertIn("user confirmed keep for this resource", receipt.structured_content["detail"])
                    self.assertIn("follow it unless the user says otherwise", receipt.structured_content["detail"])
                    # A contradiction without the user's new words is refused, and says why.
                    refused = await decide(second, "two", "stop", resource="test dev server",
                                           reason="done with it", sources=["observed: check finished"])
                    self.assertTrue(refused.is_error)
                    self.assertIn("user confirmed keep", refused.content[0].text)
                    self.assertIn("user:", refused.content[0].text)
                    by_id = await decide(second, "two", "stop", memory_event_id=saved.structured_content["event_id"])
                    self.assertTrue(by_id.is_error)
                    # Following the saved entry needs no new words and writes no duplicate.
                    followed = await decide(second, "two", "keep")
                    self.assertFalse(followed.is_error, followed.content)
                    self.assertEqual(followed.structured_content["event_id"], saved.structured_content["event_id"])
                    self.assertIn("Followed the saved memory", followed.structured_content["detail"])
                    second.terminate(); second.wait(timeout=5)
                    # Session three: the user changes their mind; the same entry is revised.
                    third = spawn(); children.append(third)
                    await note(third, "three")
                    corrected = await decide(third, "three", "stop", resource="a differently worded name",
                                             reason="the user said to stop it from now on",
                                             sources=["user: no, stop it after the task from now on"])
                    self.assertFalse(corrected.is_error, corrected.content)
                    guidance = await client.call_tool("uncamp_get_project_guidance", args)
                    self.assertEqual([row["id"] for row in guidance.structured_content["catalogue"]],
                                     ["resource:test-dev-server"])
                    third.terminate(); third.wait(timeout=5)
                    fourth = spawn(); children.append(fourth)
                    receipt = await note(fourth, "four")
                    rows = receipt.structured_content["saved_memory"]
                    self.assertEqual((rows[0]["decision"], rows[0]["user_confirmed"]), ("stop", True))
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
        asyncio.run(run())

    def test_saved_memory_without_a_decision_word_is_still_returned(self):
        async def run():
            children = []
            try:
                async with self.client() as client:
                    args = {"project_path": str(self.root)}
                    first = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "web"], cwd=self.root)
                    children.append(first)
                    note = await client.call_tool("uncamp_note_workload", {**args, "pid": first.pid, "session_id": "a", "kind": "web app"})
                    saved = await client.call_tool("uncamp_record_resource_decision", {
                        **args, "pid": first.pid, "session_id": "a", "decision": "keep", "resource": "web app",
                        "reason": "asked", "sources": ["user: leave the web app running"], "agent": "test"})
                    self.assertFalse(saved.is_error, saved.content)
                    guidance = await client.call_tool("uncamp_get_project_guidance", args)
                    current = guidance.structured_content["catalogue"][0]
                    # An agent rewrites the entry in its own words, with no leading decision word.
                    rewrite = await client.call_tool("uncamp_record_project_guidance", {
                        **args, "item": {"id": current["id"], "name": "web app", "kind": "runtime resource", "location": str(self.root)},
                        "recommendations": [{"situation": "web app started", "recommendation": "Leave it running after verification.",
                                             "scope": "this project", "conditions": [], "rechecks": ["same process"],
                                             "evidence": "user said so", "sources": ["user: leave the web app running"]}],
                        "claim": "verified", "agent": "test", "session_id": "a", "base_event_id": current["event_id"]})
                    self.assertFalse(rewrite.is_error, rewrite.content)
                    first.terminate(); first.wait(timeout=5)
                    second = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "web"], cwd=self.root)
                    children.append(second)
                    receipt = await client.call_tool("uncamp_note_workload", {**args, "pid": second.pid, "session_id": "b", "kind": "web app"})
                    rows = receipt.structured_content["saved_memory"]
                    self.assertEqual(len(rows), 1)
                    # The rewrite has no decision word; the last decision recorded for the resource still stands.
                    self.assertEqual(rows[0]["decision"], "keep")
                    self.assertTrue(rows[0]["user_confirmed"])
                    self.assertIn("user confirmed keep for this resource", receipt.structured_content["detail"])
                    refused = await client.call_tool("uncamp_record_resource_decision", {
                        **args, "pid": second.pid, "session_id": "b", "decision": "stop", "resource": "web app",
                        "reason": "done", "sources": ["observed: finished"], "agent": "test"})
                    self.assertTrue(refused.is_error)
                    self.assertIn("user confirmed keep", refused.content[0].text)
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
        asyncio.run(run())

    def test_memory_tools_list_view_edit_and_delete_with_user_words(self):
        """The four memory tools: read freely; edit and delete only with the user's own words; delete is Trash-only."""
        async def run():
            children = []
            try:
                async with self.client() as client:
                    args = {"project_path": str(self.root)}
                    empty = await client.call_tool("uncamp_list_memory", args)
                    self.assertFalse(empty.is_error, empty.content)
                    self.assertEqual((empty.structured_content["count"], empty.structured_content["entries"]), (0, []))

                    first = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "memory-tools"], cwd=self.root)
                    children.append(first)
                    await client.call_tool("uncamp_note_workload", {**args, "pid": first.pid, "session_id": "m1", "kind": "dev server"})
                    saved = await client.call_tool("uncamp_record_resource_decision", {
                        **args, "pid": first.pid, "session_id": "m1", "decision": "keep", "resource": "dev server",
                        "reason": "the user wants it up", "sources": ["user: keep the dev server running"], "agent": "test"})
                    self.assertFalse(saved.is_error, saved.content)

                    listed = await client.call_tool("uncamp_list_memory", args)
                    self.assertFalse(listed.is_error, listed.content)
                    self.assertEqual(listed.structured_content["count"], 1)
                    entry = listed.structured_content["entries"][0]
                    for field in ("id", "name", "kind", "location", "event_id", "file", "summary"):
                        self.assertIn(field, entry)
                    self.assertTrue(Path(entry["file"]).is_file())
                    self.assertEqual(Path(entry["file"]).parent, self.memory)
                    self.assertEqual(entry["decision"], "keep")
                    self.assertTrue(entry["user_confirmed"])

                    viewed = await client.call_tool("uncamp_view_memory", {**args, "item_id": entry["id"]})
                    self.assertFalse(viewed.is_error, viewed.content)
                    self.assertEqual(viewed.structured_content["event_id"], entry["event_id"])
                    self.assertEqual(viewed.structured_content["markdown"], Path(entry["file"]).read_text(encoding="utf-8"))
                    self.assertEqual(viewed.structured_content["history"], [entry["event_id"]])
                    missing = await client.call_tool("uncamp_view_memory", {**args, "item_id": "no-such-entry"})
                    self.assertTrue(missing.is_error)

                    new_recommendations = [{
                        "situation": "The dev server was started for a task",
                        "recommendation": "stop: stop the dev server when the task ends.",
                        "scope": "this project", "conditions": [], "rechecks": ["same command"],
                        "evidence": "the user changed their mind", "sources": ["user: actually stop it after each task"]}]
                    refused = await client.call_tool("uncamp_edit_memory", {
                        **args, "item_id": entry["id"], "base_event_id": entry["event_id"],
                        "recommendations": new_recommendations, "reason": "tidy up", "sources": ["observed: idle"]})
                    self.assertTrue(refused.is_error)
                    self.assertIn("user:", refused.content[0].text)
                    unchanged = await client.call_tool("uncamp_list_memory", args)
                    self.assertEqual(unchanged.structured_content["entries"][0]["event_id"], entry["event_id"])

                    edited = await client.call_tool("uncamp_edit_memory", {
                        **args, "item_id": entry["id"], "base_event_id": entry["event_id"],
                        "recommendations": new_recommendations, "reason": "the user changed their mind",
                        "sources": ["user: actually stop it after each task"]})
                    self.assertFalse(edited.is_error, edited.content)
                    self.assertEqual(edited.structured_content["status"], "edited")
                    self.assertEqual(edited.structured_content["revision_of"], entry["event_id"])
                    stale = await client.call_tool("uncamp_edit_memory", {
                        **args, "item_id": entry["id"], "base_event_id": entry["event_id"],
                        "recommendations": new_recommendations, "reason": "again",
                        "sources": ["user: actually stop it after each task"]})
                    self.assertTrue(stale.is_error)
                    after_edit = await client.call_tool("uncamp_view_memory", {**args, "item_id": entry["id"]})
                    self.assertEqual(after_edit.structured_content["event_id"], edited.structured_content["event_id"])
                    self.assertEqual(after_edit.structured_content["history"],
                                     [entry["event_id"], edited.structured_content["event_id"]])
                    self.assertIn("stop the dev server", after_edit.structured_content["markdown"])
                    relisted = await client.call_tool("uncamp_list_memory", args)
                    self.assertEqual(relisted.structured_content["entries"][0]["decision"], "stop")

                    files = sorted(self.memory.glob("*.md"))
                    self.assertEqual(len(files), 2)
                    no_words = await client.call_tool("uncamp_delete_memory", {
                        **args, "item_id": entry["id"], "reason": "cleanup", "sources": ["observed: stale"]})
                    self.assertTrue(no_words.is_error)
                    self.assertIn("user:", no_words.content[0].text)
                    self.assertEqual(sorted(self.memory.glob("*.md")), files)

                    deleted = await client.call_tool("uncamp_delete_memory", {
                        **args, "item_id": entry["id"], "reason": "the user asked to forget it",
                        "sources": ["user: forget what you saved about the dev server"]})
                    self.assertFalse(deleted.is_error, deleted.content)
                    self.assertEqual(deleted.structured_content["status"], "moved_to_trash")
                    self.assertEqual(len(deleted.structured_content["trash_destinations"]), 2)
                    for destination in deleted.structured_content["trash_destinations"]:
                        self.assertTrue(Path(destination).exists(), destination)
                    self.assertEqual(list(self.memory.glob("*.md")), [])
                    gone = await client.call_tool("uncamp_list_memory", args)
                    self.assertEqual(gone.structured_content["count"], 0)

                    first.terminate(); first.wait(timeout=5)
                    second = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "memory-tools"], cwd=self.root)
                    children.append(second)
                    receipt = await client.call_tool("uncamp_note_workload", {**args, "pid": second.pid, "session_id": "m2", "kind": "dev server"})
                    self.assertFalse(receipt.is_error, receipt.content)
                    self.assertEqual(receipt.structured_content.get("saved_memory") or [], [])
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
