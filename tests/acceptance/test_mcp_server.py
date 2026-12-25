"""Black-box stdio checks, using only Python's standard library and this build.

Replaces event-schema/tool-shape tests under the approved simplification plan.
Safety contracts remain: exact identities, path/irreversible approvals, keeps, opt-outs,
worktree scoping, stale writes and evidence-backed agent-reported completion.
"""
from __future__ import annotations
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REVIEW = {"summary": "Checked fixture project configuration, task activity and scoped native evidence beyond records", "candidates_reconciled": True, "gaps": []}

REPO = Path(__file__).resolve().parents[2]

class MCP:
    def __init__(self, env):
        self.proc = subprocess.Popen(["node", str(REPO / "dist/cli.js"), "mcp"], env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.lines = queue.Queue()
        def reader():
            for line in self.proc.stdout:
                self.lines.put(line)
        self.thread = threading.Thread(target=reader, daemon=True); self.thread.start()
        self.notifications = []
        self.seq = 0
        self.initialized = self.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "acceptance", "version": "1"}})
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"); self.proc.stdin.flush()
    def request(self, method, params):
        self.seq += 1
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params}) + "\n"); self.proc.stdin.flush()
        while True:
            try: response = json.loads(self.lines.get(timeout=30))
            except queue.Empty: raise AssertionError("MCP response timed out")
            if "method" in response:
                self.notifications.append(response)
            if response.get("id") == self.seq:
                if "error" in response: raise AssertionError(response["error"])
                return response["result"]
    def call(self, name, /, **args):
        result = self.request("tools/call", {"name": name, "arguments": args})
        text = result["content"][0]["text"]
        return (False, text) if result.get("isError") else (True, json.loads(text))
    def close(self):
        self.proc.stdin.close()
        try: self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired: self.proc.terminate(); self.proc.wait(timeout=5)
        self.thread.join(timeout=2)
        self.proc.stdout.close(); self.proc.stderr.close()

class MCPServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="uncamp-mcp-"); self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve(); self.root = self.base / "project"; self.root.mkdir()
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True)
        (self.root / ".uncamp").mkdir()
        (self.root / ".uncamp/preferences.json").write_text('{"configured":true,"agents":[],"suppressed_items":[]}')
        self.env = {**os.environ, "HOME": str(self.base), "UNCAMP_HOME": str(self.base / "global"),
                           "UNCAMP_CLAUDE_CLI": "false", "UNCAMP_CODEX_CLI": "false"}
        self.client = MCP(self.env)
        self.addCleanup(self.client.close)
        self.args = {"project_path": str(self.root), "session_id": "acceptance"}
    def call(self, name, /, **args): return self.client.call(name, **{**self.args, **args})
    def ok(self, name, /, **args):
        if name == "record_action_verification": args.setdefault("verification_method", "Inspected current native project state")
        success, data = self.call(name, **args); self.assertTrue(success, data); return data
    def link_unlinked(self, client=None, **args):
        # Requirement (5 Dec 2026): each decided resource links reusable guidance or a reason.
        # These fixtures are one-offs; dedicated tests cover writing and reusing notes.
        client = client or self.client
        success, status = client.call("review_recorded_resources", **{**self.args, **args})
        self.assertTrue(success, status)
        for row in status["current_task"]["resources"]:
            d = row.get("decision") or {}
            if d and not d.get("memory_name") and not d.get("no_guidance_reason"):
                success, data = client.call("link_resource_guidance", **{**self.args, **args, "session_id": status["current_task"]["session_id"]}, resource_id=row["id"], no_guidance_reason="Fixture one-off")
                self.assertTrue(success, data)
    def close(self, /, **args):
        self.link_unlinked(**{k: v for k, v in args.items() if k == "session_id"})
        return self.ok("finish_project_review", **args)
    def refuses(self, name, /, **args):
        success, data = self.call(name, **args); self.assertFalse(success, data); return data
    def test_publish_shared_guidance_keeps_legacy_state_local_and_requires_approval(self):
        (self.root / ".gitignore").write_text(".uncamp/\n")
        self.ok("list_resource_guidance")
        local = self.ok("save_resource_guidance", name="fixture.md",
                        markdown="# Fixture\n\n## Review\nUse this machine's /tmp/private path.\n")
        shared = "# Fixture\n\n## Review\nFind the project fixture and verify current consumers.\n"
        self.refuses("publish_shared_guidance", name="fixture.md", markdown=shared, source_hash=local["hash"])
        result = self.ok("publish_shared_guidance", name="fixture.md", markdown=shared,
                         source_hash=local["hash"], user_approval="Approved exact shared note")
        self.assertEqual((self.root / ".uncamp/shared/fixture.md").read_text(), shared)
        self.assertEqual(len(result["onboarding_files"]), 3)
        for instruction in (self.root / "AGENTS.md", self.root / "CLAUDE.md", self.root / ".cursor/rules/uncamp-shared.mdc"):
            self.assertIn("Would you like me to install Uncamp", instruction.read_text())
        self.assertIn("/tmp/private", (self.root / ".uncamp/memory/fixture.md").read_text())
        listed = self.ok("list_shared_guidance")
        self.assertEqual([n["name"] for n in listed["notes"]], ["fixture.md"])
        self.assertEqual(self.ok("read_shared_guidance", name="fixture.md")["hash"], result["hash"])
        ignored = subprocess.run(["git", "-C", str(self.root), "check-ignore", "-q", ".uncamp/shared/fixture.md"])
        self.assertEqual(ignored.returncode, 0)
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.root), "ls-files", ".uncamp"], text=True), "")
        subprocess.run(["git", "-C", str(self.root), "add", "-f", ".uncamp/shared/fixture.md"], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", ".gitignore", "AGENTS.md", "CLAUDE.md", ".cursor/rules/uncamp-shared.mdc"], check=True)
        staged = subprocess.check_output(["git", "-C", str(self.root), "diff", "--cached", "--name-only"], text=True).splitlines()
        self.assertEqual(staged, [".cursor/rules/uncamp-shared.mdc", ".gitignore", ".uncamp/shared/fixture.md", "AGENTS.md", "CLAUDE.md"])
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "publish reviewed guidance"], check=True)
        clone = self.base / "clone"
        subprocess.run(["git", "clone", "-q", str(self.root), str(clone)], check=True)
        self.assertFalse((clone / ".uncamp/memory").exists())
        self.assertFalse((clone / ".uncamp/sessions").exists())
        self.assertFalse((clone / ".uncamp/preferences.json").exists())
        ok, note = self.client.call("read_shared_guidance", project_path=str(clone), name="fixture.md")
        self.assertTrue(ok, note)
        self.assertEqual(note["markdown"], shared)
        ok, _ = self.client.call("read_resource_guidance", project_path=str(clone), name="fixture.md")
        self.assertFalse(ok)
        ok, setup = self.client.call("enable_project_tracking", project_path=str(clone), agent="codex")
        self.assertTrue(ok, setup)
        self.assertTrue(setup["first_use"])
        self.assertIn("only published guidance", setup["next"])
        ok, _ = self.client.call("disable_project_tracking", project_path=str(clone))
        self.assertTrue(ok)
        ok, resumed = self.client.call("enable_project_tracking", project_path=str(clone), agent="codex")
        self.assertTrue(ok, resumed)
        self.assertFalse(resumed["first_use"])
    def test_learn_without_correction_then_reuse_in_fresh_connection(self):
        # Requirement (5 Dec 2026): reusable handling is remembered for any outcome without a user
        # correction, and a later session finds, verifies (reads) and cites it. Task state keeps this
        # resource's decision/outcome; memory keeps guidance. Closure needs a link or a reason.
        rid = self.ok("record_resource_identity", name="Fixture preview", location="native://preview-1")["resource"]["id"]
        self.ok("record_resource_action", resource_id=rid, action="stop", basis="Started for a check; no consumer remains")
        done = self.ok("record_action_verification", resource_id=rid, status="handled", evidence="Stopped; port free")
        self.assertIn("Fixture preview", done["next"])
        self.assertIn("memory link missing", self.refuses("finish_project_review", review=REVIEW))
        self.assertIn("list the memory catalogue", self.refuses("save_resource_guidance", name="fixture-preview.md", markdown="# Fixture preview\n\n## After a check\nStop.\n", resource_ids=[rid]))
        self.ok("list_resource_guidance")
        wrote = self.ok("save_resource_guidance", name="fixture-preview.md", markdown="# Fixture preview\n\n## After a task check\nStop when no consumer remains; verify the port is free.\n", resource_ids=[rid])
        self.assertEqual(wrote["linked_resources"], [rid])
        closed = self.ok("finish_project_review", review=REVIEW)
        self.assertEqual(closed["resources"][0]["memory_name"], "fixture-preview.md")
        self.assertEqual(closed["resources"][0]["result"]["status"], "handled")
        later = MCP({**self.env, "CLAUDE_SESSION_ID": "later-session"}); self.addCleanup(later.close)
        def call(tool, **args): return later.call(tool, project_path=str(self.root), **args)
        ok, noted = call("record_resource_identity", name="Fixture preview", location="native://preview-2"); self.assertTrue(ok, noted)
        sid, rid2 = noted["session_id"], noted["resource"]["id"]
        self.assertNotEqual(sid, "acceptance")
        ok, catalogue = call("list_resource_guidance"); self.assertTrue(ok)
        self.assertIn("fixture-preview.md", [n["name"] for n in catalogue["notes"]])
        ok, data = call("record_resource_action", session_id=sid, resource_id=rid2, action="stop", basis="Followed note", memory_name="fixture-preview.md")
        self.assertFalse(ok); self.assertIn("read fixture-preview.md in this task", data)
        ok, note = call("read_resource_guidance", name="fixture-preview.md"); self.assertTrue(ok)
        ok, data = call("record_resource_action", session_id=sid, resource_id=rid2, action="stop", basis="Note conditions verified: no consumer", memory_name="fixture-preview.md"); self.assertTrue(ok, data)
        self.assertEqual(data["decision"]["memory_hash"], note["hash"])
        ok, data = call("record_action_verification", session_id=sid, resource_id=rid2, status="handled", verification_method="Inspected current native process and port state", evidence="Stopped; port free"); self.assertTrue(ok, data)
        ok, data = call("finish_project_review", session_id=sid, review=REVIEW); self.assertTrue(ok, data)
        self.assertEqual(data["resources"][0]["memory_name"], "fixture-preview.md")

    def test_linked_memory_rejects_undecided_resources_before_writing(self):
        # A rejected resource_ids link must not leave a partial note behind.
        row = self.ok("record_resource_identity", name="Fixture cache", location="/workspace/project/cache/index.db")["resource"]
        self.ok("list_resource_guidance")
        self.assertIn("record the decision first", self.refuses(
            "save_resource_guidance", name="fixture-cache.md",
            markdown="# Fixture cache\n\n## Review\nCheck its project rebuild source.\n",
            resource_ids=[row["id"]],
        ))
        catalogue = self.ok("list_resource_guidance")
        self.assertNotIn("fixture-cache.md", [note["name"] for note in catalogue["notes"]])
        self.ok("record_resource_action", resource_id=row["id"], action="Leave the tracked fixture in place",
                disposition="leave", basis="Git confirms this exact fixture is tracked")
        wrote = self.ok("save_resource_guidance", name="fixture-cache.md",
                        markdown="# Fixture cache\n\n## Review\nCheck its project rebuild source.\n",
                        resource_ids=[row["id"]])
        self.assertEqual(wrote["linked_resources"], [row["id"]])
    def test_irreversible_approval_nested_projects_version_and_duplicate_guard(self):
        # Requirements (5 Dec 2026 review): irreversible native actions record the user's approval;
        # status reports the running version and an enclosing configured project; a new note needs a
        # catalogue listing that is still current, so concurrent creation cannot silently duplicate.
        rid = self.ok("record_resource_identity", name="Fixture volumes", location="native://volumes")["resource"]["id"]
        self.assertIn("irreversible", self.refuses("record_resource_action", resource_id=rid, action="handle", basis="Delete", irreversible=True))
        self.assertIn("exact identity", self.refuses("record_resource_action", resource_id=rid, action="Delete this exact resource", basis="Delete",
                                                    irreversible=True, approved_identity="native://other", user_approval="Approved"))
        d = self.ok("record_resource_action", resource_id=rid, action="Delete this exact resource", basis="Delete", irreversible=True,
                    approved_identity="native://volumes", user_approval="Approved")
        self.assertEqual(d["decision"]["user_approval"], "Approved")
        self.assertEqual(d["decision"]["approved_identity"], "native://volumes")
        status = self.ok("review_recorded_resources")
        self.assertEqual(status["uncamp_version"], json.loads((REPO / "package.json").read_text())["version"])
        self.assertNotIn("enclosing_project", status)
        child = self.root / "nested"; child.mkdir(); subprocess.run(["git", "init", "--quiet", str(child)], check=True)
        (child / ".uncamp").mkdir(); (child / ".uncamp/preferences.json").write_text('{"configured":true,"agents":[],"suppressed_items":[]}')
        nested = self.ok("review_recorded_resources", project_path=str(child))
        self.assertEqual(nested["enclosing_project"], str(self.root)); self.assertIn("owns", nested["nesting"])
        self.ok("list_resource_guidance")
        other = MCP(self.env); self.addCleanup(other.close)
        success, _ = other.call("list_resource_guidance", **self.args); self.assertTrue(success)
        success, data = other.call("save_resource_guidance", **self.args, name="volumes.md", markdown="# Volumes\n\n## Orphaned\nAsk first.\n"); self.assertTrue(success, data)
        self.assertIn("list the memory catalogue", self.refuses("save_resource_guidance", name="volumes-2.md", markdown="# Volumes\n\n## Orphaned\nAsk.\n"))
    def test_finish_requires_reconciled_review_and_preserves_empty_partial_coverage(self):
        # Approved review contract: no review or unreconciled candidates cannot close.
        tools = self.client.request("tools/list", {})["tools"]
        finish_tool = next(tool for tool in tools if tool["name"] == "finish_project_review")
        self.assertIn("Success explicitly returns status 'closed'", finish_tool["description"])
        self.assertIn("a tool error or refusal means the review remains pending", finish_tool["description"])
        success, error = self.client.call("finish_project_review", **self.args)
        self.assertFalse(success, error)
        success, error = self.client.call("finish_project_review", **self.args,
            review={**REVIEW, "candidates_reconciled": False})
        self.assertFalse(success, error)
        self.assertNotIn("ended_at", self.ok("review_recorded_resources")["current_task"])
        review = {**REVIEW, "gaps": ["Builder socket unavailable; related images and cache not inspected"]}
        closed = self.close(review=review)
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["discovery"], "partial")
        self.assertEqual(closed["resources"], [])
        self.assertEqual(closed["review"], review)
        history = self.ok("review_recorded_resources", session_id=closed["next_session_id"], include_previous_sessions=True)
        self.assertEqual(history["previous_sessions"]["sessions"][0]["review"], review)
        self.assertEqual(history["previous_sessions"]["sessions"][0]["discovery"], "partial")
        saved = (self.root / ".uncamp/sessions/acceptance.json").read_bytes()
        retry = self.close(review=REVIEW)
        # Diagnostics count calls; the immutable closure payload and on-disk task must match.
        self.assertEqual({k:v for k,v in retry.items() if k != "diagnostics"},
                         {k:v for k,v in closed.items() if k != "diagnostics"})
        self.assertEqual((self.root / ".uncamp/sessions/acceptance.json").read_bytes(), saved)

    def test_discovery_plain_memory_corrections_and_stale_writes(self):
        tools = self.client.request("tools/list", {})["tools"]
        self.assertEqual({t["name"] for t in tools}, {
            "enable_project_tracking", "disable_project_tracking", "review_recorded_resources", "protect_project_paths",
            "list_resource_guidance", "read_resource_guidance", "save_resource_guidance", "list_shared_guidance", "read_shared_guidance", "publish_shared_guidance", "record_resource_identity",
            "record_resource_action", "record_pending_question", "record_action_verification", "inspect_retirement_path",
            "finish_project_review", "link_resource_guidance", "link_historical_reassessment"})
        review_tool = next(t for t in tools if t["name"] == "review_recorded_resources")
        self.assertIn("by default", review_tool["description"])
        self.assertIn("current_task", review_tool["description"])
        identity_tool = next(t for t in tools if t["name"] == "record_resource_identity")
        self.assertIn("exactly one", identity_tool["description"])
        self.assertIn("never bundle", identity_tool["description"])
        self.assertEqual(self.ok("list_resource_guidance")["notes"], [])
        text = "# Database\n\n## After a task\nLeave it running. User said: keep it between sessions.\n"
        self.ok("list_resource_guidance")
        first = self.ok("save_resource_guidance", name="database.md", markdown=text)
        self.assertEqual(Path(first["path"]).read_text(), text)
        read = self.ok("read_resource_guidance", name="database.md"); self.assertEqual(read["markdown"], text)
        second = self.ok("save_resource_guidance", name="database.md", markdown="# Database\n## After a task\nStop it. User corrected: stop after each task.\n", expected_hash=first["hash"])
        self.assertNotEqual(second["hash"], first["hash"])
        self.refuses("save_resource_guidance", name="database.md", markdown=text, expected_hash=first["hash"])
        self.assertEqual((self.root / ".uncamp/memory/.history/database.md" / (first["hash"] + ".md")).read_text(), text)
        self.assertFalse((self.base / "global/index.md").exists())
    def test_pending_question_is_shared_with_parent_and_status_is_bounded(self):
        row = self.ok("record_resource_identity", name="Old backup", location="native://backup")["resource"]
        result = self.ok("record_pending_question", resource_id=row["id"],
                         question="Can this backup be removed?", recommendation="Keep until migration completes",
                         reason="It may be the only rollback copy")
        self.assertIn("wait for the user's answer", result["next"])
        status = self.ok("review_recorded_resources", include_task_activity=False)
        self.assertEqual(status["pending_questions"][0]["resource_id"], row["id"])
        self.assertNotIn("task_activity", status["current_task"])
        closed = self.ok("finish_project_review", review=REVIEW)
        self.assertEqual(closed["resources"][0]["pending_question"]["question"], "Can this backup be removed?")
        later = self.ok("review_recorded_resources", session_id=closed["next_session_id"])
        self.assertEqual(later["pending_questions"], [])
        old = later["previous_sessions"]["pending_questions"][0]
        self.assertEqual(old["resource_id"], row["id"])
        self.assertEqual(old["recommendation"], "Keep until migration completes")
        self.assertEqual(later["previous_sessions"]["totals"]["waiting_on_user"], 1)

    def test_historical_pending_questions_are_scoped_to_their_history_page(self):
        for i in range(12):
            session_id = f"waiting-{i:02d}"
            row = self.ok("record_resource_identity", session_id=session_id,
                          name=f"Waiting resource {i}", location=f"native://waiting/{i}")["resource"]
            self.ok("record_pending_question", session_id=session_id, resource_id=row["id"],
                    question=f"Question {i}?", recommendation="Leave untouched pending user reply",
                    reason="User decision is needed")
        first = self.ok("review_recorded_resources")["previous_sessions"]
        self.assertEqual(len(first["pending_questions"]), 10)
        self.assertEqual(first["totals"]["waiting_on_user"], 12)
        self.assertTrue(first["has_more"])
        second = self.ok("review_recorded_resources", history_cursor=first["next_cursor"])["previous_sessions"]
        self.assertEqual(len(second["pending_questions"]), 2)
        self.assertEqual({q["session_id"] for q in first["pending_questions"]}.isdisjoint(
            {q["session_id"] for q in second["pending_questions"]}), True)
        self.assertEqual(second["totals"]["waiting_on_user"], 12)
        self.assertFalse(second["has_more"])

    def test_native_action_vocabulary_dormant_resources_and_agent_reported_verification(self):
        tools = {tool["name"] for tool in self.client.request("tools/list", {})["tools"]}
        self.assertNotIn("uncamp_stop_workload", tools)
        self.assertNotIn("uncamp_move_to_trash", tools)
        dormant = self.ok("record_resource_identity", name="Dormant project database", location="postgres://project-db/prod")
        rid = dormant["resource"]["id"]
        decision = self.ok("record_resource_action", resource_id=rid,
            action="Restore the project-managed database configuration", disposition="act",
            basis="The project configuration shows this setup change was created for the completed task")
        self.assertEqual(decision["decision"]["action"], "Restore the project-managed database configuration")
        self.refuses("record_action_verification", resource_id=rid, status="handled", evidence="Restored")
        self.ok("record_action_verification", resource_id=rid, status="handled",
            verification_method="Compared the provider state with the project configuration",
            evidence="The completed setup change is absent; the project-managed baseline remains")
        self.ok("link_resource_guidance", resource_id=rid, no_guidance_reason="Acceptance fixture resource")
        self.assertEqual(self.close(review=REVIEW)["status"], "closed")

        # Persistent resources are recordable by exact native identity even when offline.
        next_row = self.ok("record_resource_identity", name="Stopped local environment", location="/workspace/project/.venv")
        self.assertEqual(next_row["resource"]["location"], "/workspace/project/.venv")
        self.assertNotIn("process", next_row["resource"])

    def test_native_memory_edit_preparation_progress_and_no_ui_surface(self):
        self.ok("list_resource_guidance")
        self.ok("save_resource_guidance", name="sample.md", markdown="# Sample\n## After task\nOriginal.\n")
        result = self.client.request("tools/call", {"name":"read_resource_guidance", "arguments":{**self.args,"name":"sample.md","for_edit":True}, "_meta":{"progressToken":"ux-progress"}})
        progress = [n["params"] for n in self.client.notifications if n["method"]=="notifications/progress"]
        self.assertEqual([p["progress"] for p in progress], [0, 1])
        self.assertTrue(all(p["progressToken"]=="ux-progress" for p in progress))
        self.assertTrue(progress[0]["message"].startswith("🏕️"))
        self.assertFalse(progress[1]["message"].startswith("🏕️"))
        self.assertFalse(result.get("isError"), result)
        memory = json.loads(result["content"][0]["text"])
        self.assertIn("internal file/artifact editor", memory["next"])
        self.assertEqual(self.ok("read_resource_guidance", name="sample.md", revision_hash=memory["baseline_revision"])["markdown"], memory["markdown"])
        self.refuses("read_resource_guidance", name="sample.md", for_edit=True, revision_hash=memory["baseline_revision"])
        self.assertNotIn("resources", self.client.initialized["capabilities"])
        tools = self.client.request("tools/list", {})["tools"]
        self.assertTrue(next(t for t in tools if t["name"] == "enable_project_tracking")["title"].startswith("🏕️"))
        self.assertTrue(all(not t["title"].startswith("🏕️") for t in tools if t["name"] != "enable_project_tracking"))
        self.assertTrue(all("ui" not in t.get("_meta", {}) for t in tools))
        self.assertIsNone(self.ok("review_recorded_resources")["diagnostics"]["trace_total_tokens"])
        self.refuses("read_resource_guidance", name="../outside.md", for_edit=True)

    def test_status_history_is_default_read_only_and_does_not_adopt_old_decisions(self):
        old = self.ok("record_resource_identity", session_id="old-project-task", name="Project leftover", location="native://project/old")["resource"]["id"]
        self.ok("record_resource_action", session_id="old-project-task", resource_id=old, action="keep", basis="User instruction", user_confirmation="leave this resource running")
        self.ok("record_action_verification", session_id="old-project-task", resource_id=old, status="handled", evidence="Verified native status")
        self.close(review=REVIEW, session_id="old-project-task")
        saved = (self.root / ".uncamp/sessions/old-project-task.json").read_bytes()
        status = self.ok("review_recorded_resources")
        self.assertEqual(status["current_task"]["resources"], [])
        self.assertEqual(status["previous_sessions"]["sessions"][0]["session_id"], "old-project-task")
        self.assertEqual(status["previous_sessions"]["sessions"][0]["resources"][0]["decision"]["action"], "keep")
        self.assertEqual((self.root / ".uncamp/sessions/old-project-task.json").read_bytes(), saved)
        current_only = self.ok("review_recorded_resources", include_previous_sessions=False)
        self.assertNotIn("previous_sessions", current_only)
        self.assertIn("current_task", current_only)

    def test_related_resources_remain_separate_and_link_a_watcher_to_its_job(self):
        job = self.ok("record_resource_identity", name="Release job", location="github-run:47819435978")
        watcher = self.ok(
            "record_resource_identity", name="Release watcher", location="process:94852",
            related_resource_ids=[job["resource"]["id"]],
        )
        resources = self.ok("review_recorded_resources")["current_task"]["resources"]
        self.assertEqual(len(resources), 2)
        self.assertEqual(resources[1]["related_resource_ids"], [job["resource"]["id"]])
        self.assertNotEqual(resources[0]["id"], watcher["resource"]["id"])
        self.refuses(
            "record_resource_identity", name="Self-linked watcher", location="process:94852",
            related_resource_ids=[watcher["resource"]["id"]],
        )
        self.refuses(
            "record_resource_identity", name="Unlinked watcher", location="process:94853",
            related_resource_ids=["not-a-resource-id"],
        )

    def test_unresolved_without_decision_is_visible_and_cannot_close(self):
        row = self.ok("record_resource_identity", name="Uncertain", location="native://uncertain")["resource"]["id"]
        self.ok("record_action_verification", resource_id=row, status="unresolved", evidence="Another consumer found during the task; lifecycle not established")
        state = self.ok("review_recorded_resources")
        self.assertNotIn("decision", state["current_task"]["resources"][0])
        self.assertEqual(state["current_task"]["resources"][0]["result"]["status"], "unresolved")
        self.refuses("finish_project_review", review=REVIEW)
        self.refuses("record_action_verification", resource_id=row, status="handled", verification_method="Inspected current state", evidence="No decision")

    def test_verification_tool_teaches_native_live_evidence_and_basis_specific_state(self):
        tools = self.client.request("tools/list", {})["tools"]
        verification = next(tool for tool in tools if tool["name"] == "record_action_verification")
        description = verification["description"]
        for phrase in ("native source", "app/task label", "live process/job identity", "directory exists"):
            self.assertIn(phrase, description)

    def test_compact_registration_history_details_and_diagnostics_without_extra_calls(self):
        for i in range(25):
            self.ok("list_resource_guidance")
            self.ok("list_resource_guidance"); self.ok("save_resource_guidance", name=f"resource-{i}.md", markdown=f"# Resource {i}\n## After work\nCheck consumers.")
        note = self.ok("record_resource_identity", name="Exact resource", location="native://current")
        self.assertNotIn("memory", note)
        self.assertNotIn("next", note)
        self.assertIn("estimate", note["diagnostics"]["footer"])
        read = self.ok("read_resource_guidance", name="resource-0.md")
        self.assertNotIn("revisions", read)
        self.assertIn("diagnostics", read)
        old = self.ok("record_resource_identity", session_id="old", name="Kept", location="native://kept")["resource"]["id"]
        self.ok("record_resource_action", session_id="old", resource_id=old, action="keep", basis="Detailed research", user_confirmation="leave this resource running")
        self.ok("record_action_verification", session_id="old", resource_id=old, status="handled", evidence="Detailed historical verification")
        self.ok("record_resource_identity", session_id="old", name="Pending", location="native://pending")
        history = self.ok("review_recorded_resources", history_limit=1)["previous_sessions"]
        self.assertTrue(history["has_more"])
        summary = history["sessions"][0]["resources"][0]
        self.assertEqual(summary["decision"]["user_confirmation"], "leave this resource running")
        self.assertNotIn("basis", summary["decision"])
        self.assertNotIn("evidence", summary["result"])
        detail = self.ok("review_recorded_resources", historical_session_id="old", historical_resource_id=old)
        self.assertTrue(detail["historical"])
        self.assertNotIn("resources", detail)
        self.assertEqual(detail["resource"]["result"]["evidence"], "Detailed historical verification")
        last = self.ok("review_recorded_resources", history_limit=1, history_cursor=history["next_cursor"])["previous_sessions"]
        self.assertFalse(last["has_more"])
        self.assertEqual(last["sessions"][0]["resources"][0]["location"], "native://pending")
        self.assertEqual(last["pending_questions"], [])
        self.refuses("review_recorded_resources", historical_session_id="old")
        self.refuses("review_recorded_resources", include_previous_sessions=True, historical_session_id="old", historical_resource_id=old)
        self.refuses("review_recorded_resources", include_previous_sessions=True, history_cursor="invalid")

    def test_separate_mcp_processes_cannot_overwrite_each_others_edits(self):
        from concurrent.futures import ThreadPoolExecutor
        self.ok("list_resource_guidance")
        first = self.ok("save_resource_guidance", name="shared.md", markdown="# Shared\n## After task\nOriginal.\n")
        other = MCP(self.env); self.addCleanup(other.close)
        def write(client, word):
            return client.call("save_resource_guidance", **self.args, name="shared.md", markdown=f"# Shared\n## After task\n{word}.\n", expected_hash=first["hash"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(write, client, word) for client, word in ((self.client,"one"),(other,"two"))]
            results = [f.result() for f in futures]
        self.assertEqual(sum(ok for ok,_ in results), 1)
        self.assertEqual(len(self.ok("read_resource_guidance", name="shared.md", include_revisions=True)["revisions"]), 1)

    def test_default_connection_session_is_returned_and_reused(self):
        success, note = self.client.call("record_resource_identity", project_path=str(self.root), name="Native", location="native://exact")
        self.assertTrue(success, note)
        self.assertTrue(note["session_id"])
        success, status = self.client.call("review_recorded_resources", project_path=str(self.root))
        self.assertTrue(success, status)
        self.assertEqual(status["current_task"]["session_id"], note["session_id"])
        self.assertEqual(len(status["current_task"]["resources"]), 1)

    def test_same_chat_successor_history_and_reconnect_preserve_unfinished_work(self):
        env = {**self.env, "CODEX_THREAD_ID":"same-chat"}
        client = MCP(env); self.addCleanup(client.close)
        def ok(tool, **args):
            success, result = client.call(tool, project_path=str(self.root), **args)
            self.assertTrue(success, result); return result
        first = ok("record_resource_identity", name="First task", location="native://first")
        first_id = first["session_id"]; resource_id = first["resource"]["id"]
        ok("record_resource_action", session_id=first_id, resource_id=resource_id, action="keep", basis="User instruction", user_confirmation="leave this running between tasks")
        ok("record_action_verification", session_id=first_id, resource_id=resource_id, status="handled", verification_method="Inspected the current native consumer state", evidence="Verified native consumer status")
        ok("link_resource_guidance", session_id=first_id, resource_id=resource_id, no_guidance_reason="Fixture one-off")
        closed = ok("finish_project_review", review=REVIEW, session_id=first_id)
        saved = (self.root / f".uncamp/sessions/{first_id}.json").read_bytes()
        status = ok("review_recorded_resources")
        self.assertEqual(status["current_task"]["session_id"], closed["next_session_id"])
        self.assertEqual(status["current_task"]["resources"], [])
        self.assertEqual(status["previous_sessions"]["sessions"][0]["resources"][0]["decision"]["user_confirmation"], "leave this running between tasks")
        second = ok("record_resource_identity", name="Second task", location="native://second")
        self.assertNotEqual(second["session_id"], first_id)
        self.assertNotIn("decision", second["resource"])
        reconnected = MCP(env); self.addCleanup(reconnected.close)
        success, resumed = reconnected.call("review_recorded_resources", project_path=str(self.root))
        self.assertTrue(success, resumed)
        self.assertEqual(resumed["current_task"]["session_id"], second["session_id"])
        self.assertEqual(resumed["current_task"]["resources"][0]["id"], second["resource"]["id"])
        success, _ = reconnected.call("record_resource_action", project_path=str(self.root), session_id=first_id, resource_id=resource_id, action="handle", basis="Stale closed task")
        self.assertFalse(success)
        self.assertEqual((self.root / f".uncamp/sessions/{first_id}.json").read_bytes(), saved)

    def test_empty_status_is_read_only_and_setup_hands_off_to_native_memory_assessment(self):
        sessions = self.root / ".uncamp/sessions"
        self.assertFalse(sessions.exists())
        status = self.ok("review_recorded_resources")
        self.assertEqual(status["current_task"]["resources"], [])
        self.assertIn("empty records do not prove cleanliness", status["coverage"])
        self.assertIn("authorizes no cleanup", status["coverage"])
        self.assertFalse(sessions.exists())
        setup = self.ok("enable_project_tracking", agent="claude")
        for phrase in ("native harness memories", "first use", "persistent resources", "active or dormant", "best-supported action", "specific proposal for every row", "independent record-worthiness", "Ordinary branch refs need individual records only when", "summarize routine/homogeneous candidates", "Never write 'Your choice'", "accept, correct or explicitly say to leave", "Wait for the user's response", "fresh agent session", "🏕️"):
            self.assertIn(phrase, setup["next"])
        self.assertFalse(sessions.exists())
        instruction = self.client.initialized.get("instructions", "")
        self.assertIn("older project leftovers", instruction)
        self.assertIn("coverage gaps", instruction)

    def test_linked_worktree_shares_memory_and_scopes_resource_inspection(self):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "initial"], check=True)
        linked = self.base / "linked"
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.ok("list_resource_guidance")
        self.ok("save_resource_guidance", name="shared.md", markdown="# Shared\n## After task\nCheck consumers.\n")
        read = self.ok("read_resource_guidance", project_path=str(linked), name="shared.md")
        self.assertEqual(Path(read["path"]).parent, self.root / ".uncamp/memory")
        file = linked / "scratch.txt"; file.write_text("linked output")
        measured = self.ok("inspect_retirement_path", project_path=str(linked), path="scratch.txt")
        self.assertEqual(Path(measured["path"]), file)
        outside = self.root / "unrelated.txt"; outside.write_text("main source")
        self.refuses("inspect_retirement_path", project_path=str(linked), path=str(outside))
        self.assertEqual(outside.read_text(), "main source")

    def test_disable_project_tracking_reports_emptied_rule_files_and_leaves_them_in_place(self):
        def operation(tool, **extra):
            result = subprocess.run(["node", str(REPO / "evals/e2e/mcp.mjs"), str(REPO / "dist/cli.js"), tool,
                                     json.dumps({"project_path": str(self.root), **extra})], env=self.env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        for host in ("codex", "claude", "cursor"):
            operation("enable_project_tracking", agent=host)
        result = operation("disable_project_tracking")
        for name in ("AGENTS.local.md", "CLAUDE.local.md", ".cursor/rules/uncamp.mdc"):
            path = self.root / name
            self.assertTrue(path.is_file(), name)
            self.assertNotIn("uncamp-rule:start", path.read_text())
            self.assertIn(f"left in place (empty rule file; move to Trash yourself or ask your agent): {path}", result["actions"])

    def test_handled_disk_retirement_requires_a_verified_destination(self):
        original = self.root / "generated.txt"
        destination = self.base / "retired.txt"
        original.write_text("artifact")
        inspected = self.ok("inspect_retirement_path", path=str(original))
        row = self.ok("record_resource_identity", name="Generated artifact", location=str(original))["resource"]
        self.ok("record_resource_action", resource_id=row["id"], action="Move approved file to Trash",
                basis="Reproducible", disk_retirement=True, approved_path=str(original),
                expected_fingerprint=inspected["fingerprint"], user_approval="Approved this exact fixture")
        verification = dict(resource_id=row["id"], status="handled", evidence="Checked retirement paths",
                            verification_method="Compared original and destination")
        self.refuses("record_action_verification", **verification)
        self.refuses("record_action_verification", **verification, retired_to=str(destination))
        self.ok("record_action_verification", resource_id=row["id"], status="unresolved", evidence="Move blocked")
        original.rename(destination)
        self.ok("record_action_verification", **verification, retired_to=str(destination))
        saved = self.ok("review_recorded_resources")["current_task"]["resources"][0]
        self.assertEqual(saved["result"]["retired_to"], str(destination))

    def test_opt_out_unconfigured_and_state_symlinks_fail_closed(self):
        (self.root / ".uncamp/opt-out").write_text("")
        self.refuses("list_resource_guidance"); self.refuses("record_resource_identity", name="x", location="x")
        other = self.base / "other"; other.mkdir()
        self.refuses("list_resource_guidance", project_path=str(other))
        outside = self.base / "outside"; outside.mkdir(); (other / ".uncamp").symlink_to(outside)
        self.refuses("enable_project_tracking", project_path=str(other), agent="claude")
        self.assertEqual(list(outside.iterdir()), [])

if __name__ == "__main__": unittest.main()
