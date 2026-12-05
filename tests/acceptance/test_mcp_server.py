"""Black-box stdio checks, using only Python's standard library and this build.

Replaces event-schema/tool-shape tests under the approved simplification plan.
Safety contracts remain: scoped actions, explicit consent, fresh identity/fingerprint,
keeps, opt-outs, worktrees, stale writes and verified completion.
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
                           "UNCAMP_TRASH_ROOT": str(self.base / "trash"), "UNCAMP_CLAUDE_CLI": "false", "UNCAMP_CODEX_CLI": "false"}
        self.client = MCP(self.env)
        self.addCleanup(self.client.close)
        self.args = {"project_path": str(self.root), "session_id": "acceptance"}
    def call(self, name, /, **args): return self.client.call(name, **{**self.args, **args})
    def ok(self, name, /, **args):
        success, data = self.call(name, **args); self.assertTrue(success, data); return data
    def link_unlinked(self, client=None, **args):
        # Requirement (5 Dec 2026): each decided resource links reusable guidance or a reason.
        # These fixtures are one-offs; dedicated tests cover writing and reusing notes.
        client = client or self.client
        success, status = client.call("uncamp_get_status", **{**self.args, **args})
        self.assertTrue(success, status)
        for row in status["resources"]:
            d = row.get("decision") or {}
            if d and not d.get("memory_name") and not d.get("no_guidance_reason"):
                success, data = client.call("uncamp_link_memory", **{**self.args, **args, "session_id": status["session_id"]}, resource_id=row["id"], no_guidance_reason="Fixture one-off")
                self.assertTrue(success, data)
    def close(self, /, **args):
        self.link_unlinked(**{k: v for k, v in args.items() if k == "session_id"})
        return self.ok("uncamp_finish_session", **args)
    def refuses(self, name, /, **args):
        success, data = self.call(name, **args); self.assertFalse(success, data); return data
    def child(self, label):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(90)", label], cwd=self.root)
        def cleanup():
            if proc.poll() is None: proc.terminate()
            proc.wait(timeout=5)
        self.addCleanup(cleanup); return proc
    def test_learn_without_correction_then_reuse_in_fresh_connection(self):
        # Requirement (5 Dec 2026): reusable handling is remembered for any outcome without a user
        # correction, and a later session finds, verifies (reads) and cites it. Task state keeps this
        # resource's decision/outcome; memory keeps guidance. Closure needs a link or a reason.
        rid = self.ok("uncamp_note_resource", name="Fixture preview", location="native://preview-1")["resource"]["id"]
        self.ok("uncamp_record_decision", resource_id=rid, action="stop", basis="Started for a check; no consumer remains")
        done = self.ok("uncamp_report_completion", resource_id=rid, status="handled", evidence="Stopped; port free")
        self.assertIn("Fixture preview", done["next"])
        self.assertIn("memory link missing", self.refuses("uncamp_finish_session", review=REVIEW))
        self.assertIn("list the memory catalogue", self.refuses("uncamp_write_memory", name="fixture-preview.md", markdown="# Fixture preview\n\n## After a check\nStop.\n", resource_ids=[rid]))
        self.ok("uncamp_list_memory")
        wrote = self.ok("uncamp_write_memory", name="fixture-preview.md", markdown="# Fixture preview\n\n## After a task check\nStop when no consumer remains; verify the port is free.\n", resource_ids=[rid])
        self.assertEqual(wrote["linked_resources"], [rid])
        closed = self.ok("uncamp_finish_session", review=REVIEW)
        self.assertEqual(closed["resources"][0]["memory_name"], "fixture-preview.md")
        self.assertEqual(closed["resources"][0]["result"]["status"], "handled")
        later = MCP({**self.env, "CLAUDE_SESSION_ID": "later-session"}); self.addCleanup(later.close)
        def call(tool, **args): return later.call(tool, project_path=str(self.root), **args)
        ok, noted = call("uncamp_note_resource", name="Fixture preview", location="native://preview-2"); self.assertTrue(ok, noted)
        sid, rid2 = noted["session_id"], noted["resource"]["id"]
        self.assertNotEqual(sid, "acceptance")
        ok, catalogue = call("uncamp_list_memory"); self.assertTrue(ok)
        self.assertIn("fixture-preview.md", [n["name"] for n in catalogue["notes"]])
        ok, data = call("uncamp_record_decision", session_id=sid, resource_id=rid2, action="stop", basis="Followed note", memory_name="fixture-preview.md")
        self.assertFalse(ok); self.assertIn("read fixture-preview.md in this task", data)
        ok, note = call("uncamp_read_memory", name="fixture-preview.md"); self.assertTrue(ok)
        ok, data = call("uncamp_record_decision", session_id=sid, resource_id=rid2, action="stop", basis="Note conditions verified: no consumer", memory_name="fixture-preview.md"); self.assertTrue(ok, data)
        self.assertEqual(data["decision"]["memory_hash"], note["hash"])
        ok, data = call("uncamp_report_completion", session_id=sid, resource_id=rid2, status="handled", evidence="Stopped; port free"); self.assertTrue(ok, data)
        ok, data = call("uncamp_finish_session", session_id=sid, review=REVIEW); self.assertTrue(ok, data)
        self.assertEqual(data["resources"][0]["memory_name"], "fixture-preview.md")
    def test_irreversible_approval_nested_projects_version_and_duplicate_guard(self):
        # Requirements (5 Dec 2026 review): irreversible native actions record the user's approval;
        # status reports the running version and an enclosing configured project; a new note needs a
        # catalogue listing that is still current, so concurrent creation cannot silently duplicate.
        rid = self.ok("uncamp_note_resource", name="Fixture volumes", location="native://volumes")["resource"]["id"]
        self.assertIn("irreversible", self.refuses("uncamp_record_decision", resource_id=rid, action="handle", basis="Delete", irreversible=True))
        d = self.ok("uncamp_record_decision", resource_id=rid, action="handle", basis="Delete", irreversible=True, user_approval="Yes, delete them")
        self.assertEqual(d["decision"]["user_approval"], "Yes, delete them")
        status = self.ok("uncamp_get_status")
        self.assertEqual(status["uncamp_version"], json.loads((REPO / "package.json").read_text())["version"])
        self.assertNotIn("enclosing_project", status)
        child = self.root / "nested"; child.mkdir(); subprocess.run(["git", "init", "--quiet", str(child)], check=True)
        (child / ".uncamp").mkdir(); (child / ".uncamp/preferences.json").write_text('{"configured":true,"agents":[],"suppressed_items":[]}')
        nested = self.ok("uncamp_get_status", project_path=str(child))
        self.assertEqual(nested["enclosing_project"], str(self.root)); self.assertIn("owns", nested["nesting"])
        self.ok("uncamp_list_memory")
        other = MCP(self.env); self.addCleanup(other.close)
        success, _ = other.call("uncamp_list_memory", **self.args); self.assertTrue(success)
        success, data = other.call("uncamp_write_memory", **self.args, name="volumes.md", markdown="# Volumes\n\n## Orphaned\nAsk first.\n"); self.assertTrue(success, data)
        self.assertIn("list the memory catalogue", self.refuses("uncamp_write_memory", name="volumes-2.md", markdown="# Volumes\n\n## Orphaned\nAsk.\n"))
    def test_finish_requires_reconciled_review_and_preserves_empty_partial_coverage(self):
        # Approved review contract: no review or unreconciled candidates cannot close.
        success, error = self.client.call("uncamp_finish_session", **self.args)
        self.assertFalse(success, error)
        success, error = self.client.call("uncamp_finish_session", **self.args,
            review={**REVIEW, "candidates_reconciled": False})
        self.assertFalse(success, error)
        self.assertNotIn("ended_at", self.ok("uncamp_get_status"))
        review = {**REVIEW, "gaps": ["Builder socket unavailable; related images and cache not inspected"]}
        closed = self.close(review=review)
        self.assertEqual(closed["discovery"], "partial")
        self.assertEqual(closed["resources"], [])
        self.assertEqual(closed["review"], review)
        history = self.ok("uncamp_get_status", session_id=closed["next_session_id"], include_previous_sessions=True)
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
            "uncamp_setup_project", "uncamp_remove_project", "uncamp_get_status", "uncamp_set_protected_paths",
            "uncamp_list_memory", "uncamp_read_memory", "uncamp_write_memory", "uncamp_note_resource",
            "uncamp_record_decision", "uncamp_report_completion", "uncamp_stop_workload", "uncamp_inspect_path",
            "uncamp_move_to_trash", "uncamp_finish_session", "uncamp_link_memory"})
        self.assertEqual(self.ok("uncamp_list_memory")["notes"], [])
        text = "# Database\n\n## After a task\nLeave it running. User said: keep it between sessions.\n"
        self.ok("uncamp_list_memory")
        first = self.ok("uncamp_write_memory", name="database.md", markdown=text)
        self.assertEqual(Path(first["path"]).read_text(), text)
        read = self.ok("uncamp_read_memory", name="database.md"); self.assertEqual(read["markdown"], text)
        second = self.ok("uncamp_write_memory", name="database.md", markdown="# Database\n## After a task\nStop it. User corrected: stop after each task.\n", expected_hash=first["hash"])
        self.assertNotEqual(second["hash"], first["hash"])
        self.refuses("uncamp_write_memory", name="database.md", markdown=text, expected_hash=first["hash"])
        self.assertEqual((self.root / ".uncamp/memory/.history/database.md" / (first["hash"] + ".md")).read_text(), text)
        self.assertFalse((self.base / "global/index.md").exists())
    def test_stop_keep_decoy_and_verified_closure(self):
        noted, kept, decoy = [self.child(x) for x in ("noted", "kept", "decoy")]
        stop = self.ok("uncamp_note_resource", name="Task process", pid=noted.pid)["resource"]["id"]
        keep = self.ok("uncamp_note_resource", name="Requested service", pid=kept.pid)["resource"]["id"]
        self.refuses("uncamp_stop_workload", resource_id=stop)
        self.refuses("uncamp_stop_workload", resource_id="unnoted-decoy")
        self.ok("uncamp_record_decision", resource_id=stop, action="stop", basis="Only needed for this task")
        self.refuses("uncamp_record_decision", resource_id=keep, action="keep", basis="Useful")
        self.ok("uncamp_record_decision", resource_id=keep, action="keep", basis="Current explicit user direction", user_confirmation="Leave this service running after the task")
        self.refuses("uncamp_finish_session", review=REVIEW)
        self.assertNotIn("ended_at", self.ok("uncamp_get_status"))
        self.refuses("uncamp_report_completion", resource_id=stop, status="handled", evidence="not actually stopped")
        result = self.ok("uncamp_stop_workload", resource_id=stop, grace_seconds=1)
        self.assertEqual(result["result"]["status"], "handled"); noted.wait(timeout=5)
        self.assertEqual(self.close(review=REVIEW)["status"], "closed")
        self.assertIsNone(kept.poll()); self.assertIsNone(decoy.poll())
        self.assertEqual(self.ok("uncamp_list_memory")["notes"], [])
    def test_identity_mismatch_never_signals_replacement(self):
        child = self.child("replacement")
        row = self.ok("uncamp_note_resource", name="Original", pid=child.pid)["resource"]["id"]
        file = self.root / ".uncamp/sessions/acceptance.json"; data = json.loads(file.read_text())
        data["resources"][0]["process"]["started_at"] = "old identity"; file.write_text(json.dumps(data))
        self.ok("uncamp_record_decision", resource_id=row, action="stop", basis="task complete")
        result = self.ok("uncamp_stop_workload", resource_id=row)
        self.assertIn("no signal", result["result"]["evidence"]); self.assertIsNone(child.poll())
    def test_native_resource_reports_and_saved_preference_read_in_new_session(self):
        quote = "leave the project database up between sessions"
        self.ok("uncamp_list_memory")
        self.ok("uncamp_write_memory", name="database.md", markdown=f"# Database\n## After task\nUser said: {quote}.\n")
        child = self.child("database")
        note = self.ok("uncamp_note_resource", session_id="fresh", name="Project database", pid=child.pid)
        self.assertNotIn("memory", note)
        self.assertIn("database.md", [x["name"] for x in self.ok("uncamp_list_memory")["notes"]])
        # Requirement (5 Dec 2026): the cited note is read in the task that relies on it.
        read = self.ok("uncamp_read_memory", name="database.md", session_id="fresh"); self.assertIn(quote, read["markdown"])
        self.ok("uncamp_record_decision", session_id="fresh", resource_id=note["resource"]["id"], action="keep", basis="Read memory and checked this exact service", user_confirmation=quote, memory_name="database.md")
        self.assertEqual(self.close(review=REVIEW, session_id="fresh")["status"], "closed")
        row = self.ok("uncamp_note_resource", name="Native resource", location="native://project/exact")["resource"]["id"]
        self.ok("uncamp_record_decision", resource_id=row, action="handle", basis="Documented native lifecycle")
        self.ok("uncamp_report_completion", resource_id=row, status="unresolved", evidence="Shared consumer is active")
        self.refuses("uncamp_finish_session", review=REVIEW)
        self.ok("uncamp_report_completion", resource_id=row, status="handled", evidence="Consumer ended; native tool verified exact resource idle")
        self.close(review=REVIEW)
    def test_native_memory_edit_preparation_progress_and_no_ui_surface(self):
        self.ok("uncamp_list_memory")
        self.ok("uncamp_write_memory", name="sample.md", markdown="# Sample\n## After task\nOriginal.\n")
        result = self.client.request("tools/call", {"name":"uncamp_read_memory", "arguments":{**self.args,"name":"sample.md","for_edit":True}, "_meta":{"progressToken":"ux-progress"}})
        progress = [n["params"] for n in self.client.notifications if n["method"]=="notifications/progress"]
        self.assertEqual([p["progress"] for p in progress], [0, 1])
        self.assertTrue(all(p["progressToken"]=="ux-progress" for p in progress))
        self.assertTrue(progress[0]["message"].startswith("🏕️"))
        self.assertFalse(progress[1]["message"].startswith("🏕️"))
        self.assertFalse(result.get("isError"), result)
        memory = json.loads(result["content"][0]["text"])
        self.assertIn("internal file/artifact editor", memory["next"])
        self.assertEqual(self.ok("uncamp_read_memory", name="sample.md", revision_hash=memory["baseline_revision"])["markdown"], memory["markdown"])
        self.refuses("uncamp_read_memory", name="sample.md", for_edit=True, revision_hash=memory["baseline_revision"])
        self.assertNotIn("resources", self.client.initialized["capabilities"])
        tools = self.client.request("tools/list", {})["tools"]
        self.assertTrue(all(not t["title"].startswith("🏕️") and "ui" not in t.get("_meta", {}) for t in tools))
        self.assertIsNone(self.ok("uncamp_get_status")["diagnostics"]["trace_total_tokens"])
        self.refuses("uncamp_read_memory", name="../outside.md", for_edit=True)

    def test_status_history_is_opt_in_read_only_and_does_not_adopt_old_decisions(self):
        old = self.ok("uncamp_note_resource", session_id="old-project-task", name="Project leftover", location="native://project/old")["resource"]["id"]
        self.ok("uncamp_record_decision", session_id="old-project-task", resource_id=old, action="keep", basis="User instruction", user_confirmation="leave this resource running")
        self.ok("uncamp_report_completion", session_id="old-project-task", resource_id=old, status="handled", evidence="Verified native status")
        self.close(review=REVIEW, session_id="old-project-task")
        saved = (self.root / ".uncamp/sessions/old-project-task.json").read_bytes()
        self.assertNotIn("previous_sessions", self.ok("uncamp_get_status"))
        status = self.ok("uncamp_get_status", include_previous_sessions=True)
        self.assertEqual(status["resources"], [])
        self.assertEqual(status["previous_sessions"]["sessions"][0]["session_id"], "old-project-task")
        self.assertEqual(status["previous_sessions"]["sessions"][0]["resources"][0]["decision"]["action"], "keep")
        self.refuses("uncamp_stop_workload", resource_id=old)
        self.assertEqual((self.root / ".uncamp/sessions/old-project-task.json").read_bytes(), saved)

    def test_unresolved_without_decision_is_visible_and_cannot_close(self):
        row = self.ok("uncamp_note_resource", name="Uncertain", location="native://uncertain")["resource"]["id"]
        self.ok("uncamp_report_completion", resource_id=row, status="unresolved", evidence="Another consumer found during the task; lifecycle not established")
        state = self.ok("uncamp_get_status")
        self.assertNotIn("decision", state["resources"][0])
        self.assertEqual(state["resources"][0]["result"]["status"], "unresolved")
        self.refuses("uncamp_finish_session", review=REVIEW)
        self.refuses("uncamp_report_completion", resource_id=row, status="handled", evidence="No decision")

    def test_compact_registration_history_details_and_diagnostics_without_extra_calls(self):
        for i in range(25):
            self.ok("uncamp_list_memory")
            self.ok("uncamp_list_memory"); self.ok("uncamp_write_memory", name=f"resource-{i}.md", markdown=f"# Resource {i}\n## After work\nCheck consumers.")
        note = self.ok("uncamp_note_resource", name="Exact resource", location="native://current")
        self.assertNotIn("memory", note)
        self.assertNotIn("next", note)
        self.assertIn("estimate", note["diagnostics"]["footer"])
        read = self.ok("uncamp_read_memory", name="resource-0.md")
        self.assertNotIn("revisions", read)
        self.assertIn("diagnostics", read)
        old = self.ok("uncamp_note_resource", session_id="old", name="Kept", location="native://kept")["resource"]["id"]
        self.ok("uncamp_record_decision", session_id="old", resource_id=old, action="keep", basis="Detailed research", user_confirmation="leave this resource running")
        self.ok("uncamp_report_completion", session_id="old", resource_id=old, status="handled", evidence="Detailed historical verification")
        self.ok("uncamp_note_resource", session_id="old", name="Pending", location="native://pending")
        history = self.ok("uncamp_get_status", include_previous_sessions=True, history_limit=1)["previous_sessions"]
        self.assertTrue(history["has_more"])
        summary = history["sessions"][0]["resources"][0]
        self.assertEqual(summary["decision"]["user_confirmation"], "leave this resource running")
        self.assertNotIn("basis", summary["decision"])
        self.assertNotIn("evidence", summary["result"])
        detail = self.ok("uncamp_get_status", historical_session_id="old", historical_resource_id=old)
        self.assertTrue(detail["historical"])
        self.assertNotIn("resources", detail)
        self.assertEqual(detail["resource"]["result"]["evidence"], "Detailed historical verification")
        last = self.ok("uncamp_get_status", include_previous_sessions=True, history_limit=1, history_cursor=history["next_cursor"])["previous_sessions"]
        self.assertFalse(last["has_more"])
        self.assertEqual(last["sessions"][0]["resources"][0]["location"], "native://pending")
        self.refuses("uncamp_get_status", history_limit=1)
        self.refuses("uncamp_get_status", historical_session_id="old")
        self.refuses("uncamp_get_status", include_previous_sessions=True, historical_session_id="old", historical_resource_id=old)
        self.refuses("uncamp_get_status", include_previous_sessions=True, history_cursor="invalid")

    def test_exact_approval_fingerprint_tracked_protected_and_trash_receipt(self):
        target = self.root / "output.txt"; target.write_text("output")
        inspect = self.ok("uncamp_inspect_path", path="output.txt")
        self.refuses("uncamp_move_to_trash", path="output.txt", expected_fingerprint=inspect["fingerprint"], user_approval="")
        target.write_text("changed")
        self.refuses("uncamp_move_to_trash", path="output.txt", expected_fingerprint=inspect["fingerprint"], user_approval="Move output.txt to Trash")
        fresh = self.ok("uncamp_inspect_path", path="output.txt")
        self.ok("uncamp_set_protected_paths", paths=[str(target)], user_instruction="Protect this output")
        self.refuses("uncamp_move_to_trash", path="output.txt", expected_fingerprint=fresh["fingerprint"], user_approval="Move output.txt to Trash")
        self.ok("uncamp_set_protected_paths", paths=[], user_instruction="Remove this additional protection")
        result = self.ok("uncamp_move_to_trash", path="output.txt", expected_fingerprint=fresh["fingerprint"], user_approval="Move output.txt to Trash")
        self.assertFalse(target.exists()); self.assertEqual(Path(result["trash_destination"]).read_text(), "changed")
        self.assertEqual(self.ok("uncamp_get_status")["resources"][0]["result"]["trash_destination"], result["trash_destination"])
        self.close(review=REVIEW)
        tracked = self.root / "tracked.txt"; tracked.write_text("source")
        subprocess.run(["git", "-C", str(self.root), "add", "tracked.txt"], check=True)
        fp = self.ok("uncamp_inspect_path", path="tracked.txt")["fingerprint"]
        self.refuses("uncamp_move_to_trash", path="tracked.txt", expected_fingerprint=fp, user_approval="Move tracked.txt")
        self.assertTrue(tracked.exists())
    def test_forgetting_and_clearing_require_exact_approval_and_preserve_setup(self):
        self.ok("uncamp_list_memory")
        first = self.ok("uncamp_write_memory", name="preview.md", markdown="# Preview\n## After task\nStop.\n")
        self.ok("uncamp_write_memory", name="preview.md", markdown="# Preview\n## After task\nKeep.\n", expected_hash=first["hash"])
        note = self.ok("uncamp_inspect_path", path=".uncamp/memory/preview.md")
        self.refuses("uncamp_move_to_trash", path=note["path"], expected_fingerprint="stale", user_approval="Forget preview.md")
        self.ok("uncamp_move_to_trash", path=note["path"], expected_fingerprint=note["fingerprint"], user_approval="Forget preview.md")
        history = self.ok("uncamp_inspect_path", path=note["revisions_path"])
        self.ok("uncamp_move_to_trash", path=history["path"], expected_fingerprint=history["fingerprint"], user_approval="Forget the exact preview.md revision directory too")
        memory = self.ok("uncamp_inspect_path", path=".uncamp/memory")
        self.ok("uncamp_move_to_trash", path=memory["path"], expected_fingerprint=memory["fingerprint"], user_approval="Clear this project's .uncamp/memory")
        self.assertFalse((self.root / ".uncamp/memory").exists())
        self.assertTrue((self.root / ".uncamp/preferences.json").exists()); self.close(review=REVIEW)
    def test_separate_mcp_processes_cannot_overwrite_each_others_edits(self):
        from concurrent.futures import ThreadPoolExecutor
        self.ok("uncamp_list_memory")
        first = self.ok("uncamp_write_memory", name="shared.md", markdown="# Shared\n## After task\nOriginal.\n")
        other = MCP(self.env); self.addCleanup(other.close)
        def write(client, word):
            return client.call("uncamp_write_memory", **self.args, name="shared.md", markdown=f"# Shared\n## After task\n{word}.\n", expected_hash=first["hash"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(write, client, word) for client, word in ((self.client,"one"),(other,"two"))]
            results = [f.result() for f in futures]
        self.assertEqual(sum(ok for ok,_ in results), 1)
        self.assertEqual(len(self.ok("uncamp_read_memory", name="shared.md", include_revisions=True)["revisions"]), 1)

    def test_default_connection_session_is_returned_and_reused(self):
        success, note = self.client.call("uncamp_note_resource", project_path=str(self.root), name="Native", location="native://exact")
        self.assertTrue(success, note)
        self.assertTrue(note["session_id"])
        success, status = self.client.call("uncamp_get_status", project_path=str(self.root))
        self.assertTrue(success, status)
        self.assertEqual(status["session_id"], note["session_id"])
        self.assertEqual(len(status["resources"]), 1)

    def test_same_chat_successor_history_and_reconnect_preserve_unfinished_work(self):
        env = {**self.env, "CODEX_THREAD_ID":"same-chat"}
        client = MCP(env); self.addCleanup(client.close)
        def ok(tool, **args):
            success, result = client.call(tool, project_path=str(self.root), **args)
            self.assertTrue(success, result); return result
        first = ok("uncamp_note_resource", name="First task", location="native://first")
        first_id = first["session_id"]; resource_id = first["resource"]["id"]
        ok("uncamp_record_decision", session_id=first_id, resource_id=resource_id, action="keep", basis="User instruction", user_confirmation="leave this running between tasks")
        ok("uncamp_report_completion", session_id=first_id, resource_id=resource_id, status="handled", evidence="Verified native consumer status")
        ok("uncamp_link_memory", session_id=first_id, resource_id=resource_id, no_guidance_reason="Fixture one-off")
        closed = ok("uncamp_finish_session", review=REVIEW, session_id=first_id)
        saved = (self.root / f".uncamp/sessions/{first_id}.json").read_bytes()
        status = ok("uncamp_get_status", include_previous_sessions=True)
        self.assertEqual(status["session_id"], closed["next_session_id"])
        self.assertEqual(status["resources"], [])
        self.assertEqual(status["previous_sessions"]["sessions"][0]["resources"][0]["decision"]["user_confirmation"], "leave this running between tasks")
        second = ok("uncamp_note_resource", name="Second task", location="native://second")
        self.assertNotEqual(second["session_id"], first_id)
        self.assertNotIn("decision", second["resource"])
        reconnected = MCP(env); self.addCleanup(reconnected.close)
        success, resumed = reconnected.call("uncamp_get_status", project_path=str(self.root))
        self.assertTrue(success, resumed)
        self.assertEqual(resumed["session_id"], second["session_id"])
        self.assertEqual(resumed["resources"][0]["id"], second["resource"]["id"])
        success, _ = reconnected.call("uncamp_record_decision", project_path=str(self.root), session_id=first_id, resource_id=resource_id, action="handle", basis="Stale closed task")
        self.assertFalse(success)
        self.assertEqual((self.root / f".uncamp/sessions/{first_id}.json").read_bytes(), saved)

    def test_consecutive_standalone_trash_and_registered_approval_preserve_receipts(self):
        receipts = []
        snapshots = {}
        for name in ("one.txt", "two.txt"):
            path = self.root / name; path.write_text(name)
            measured = self.ok("uncamp_inspect_path", path=name)
            moved = self.ok("uncamp_move_to_trash", path=name, expected_fingerprint=measured["fingerprint"], user_approval=f"Move exact path {path} to Trash")
            self.assertTrue(moved["session_closed"])
            self.assertEqual(moved["discovery"], "not_reported")
            receipts.append(moved["session_id"])
            snapshots[moved["session_id"]] = (self.root / f".uncamp/sessions/{moved['session_id']}.json").read_bytes()
        self.assertEqual(len(set(receipts)), 2)
        path = self.root / "three.txt"; path.write_text("three")
        noted = self.ok("uncamp_note_resource", name="Third output", location=str(path))
        measured = self.ok("uncamp_inspect_path", path=str(path))
        moved = self.ok("uncamp_move_to_trash", session_id=noted["session_id"], resource_id=noted["resource"]["id"], path=str(path), expected_fingerprint=measured["fingerprint"], user_approval=f"Move exact path {path} to Trash")
        self.assertFalse(path.exists())
        self.assertFalse(moved["session_closed"])
        current = self.ok("uncamp_get_status")
        self.assertEqual(current["resources"][0]["decision"]["action"], "handle")
        self.close(review=REVIEW, session_id=noted["session_id"])
        history = self.ok("uncamp_get_status", include_previous_sessions=True)
        self.assertEqual(history["resources"], [])
        self.assertEqual(len(history["previous_sessions"]["sessions"]), 3)
        for sid, before in snapshots.items():
            self.assertEqual((self.root / f".uncamp/sessions/{sid}.json").read_bytes(), before)

    def test_trash_approval_does_not_silently_override_a_keep(self):
        path = self.root / "kept.txt"; path.write_text("keep")
        noted = self.ok("uncamp_note_resource", name="Kept file", location=str(path))
        self.ok("uncamp_record_decision", resource_id=noted["resource"]["id"], action="keep", basis="User instruction", user_confirmation="leave this file here")
        measured = self.ok("uncamp_inspect_path", path=str(path))
        for extra in ({}, {"resource_id":noted["resource"]["id"]}):
            message = self.refuses("uncamp_move_to_trash", path=str(path), expected_fingerprint=measured["fingerprint"], user_approval=f"Move {path}", **extra)
            self.assertIn("explicitly kept", message)
        self.assertEqual(path.read_text(), "keep")
        self.assertEqual(self.ok("uncamp_get_status")["resources"][0]["decision"]["action"], "keep")

    def test_concurrent_standalone_moves_keep_both_verified_receipts(self):
        from concurrent.futures import ThreadPoolExecutor
        env = {**self.env, "CODEX_THREAD_ID":"trash-race"}
        clients = [MCP(env), MCP(env)]
        for client in clients: self.addCleanup(client.close)
        requests = []
        for name in ("parallel-one.txt", "parallel-two.txt"):
            path = self.root / name; path.write_text(name)
            measured = self.ok("uncamp_inspect_path", path=str(path))
            requests.append({"project_path":str(self.root), "path":str(path), "expected_fingerprint":measured["fingerprint"], "user_approval":f"Move exact path {path} to Trash"})
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(client.call, "uncamp_move_to_trash", **request) for client, request in zip(clients, requests)]
            results = [f.result() for f in futures]
        self.assertTrue(all(success for success, _ in results), results)
        for (_, result), request in zip(results, requests):
            self.assertFalse(Path(request["path"]).exists())
            self.assertEqual(Path(result["trash_destination"]).read_text(), Path(request["path"]).name)
        success, status = clients[0].call("uncamp_get_status", project_path=str(self.root))
        self.assertTrue(success, status)
        if status["resources"]:
            self.link_unlinked(clients[0], session_id=status["session_id"])
            success, closed = clients[0].call("uncamp_finish_session", review=REVIEW, project_path=str(self.root), session_id=status["session_id"])
            self.assertTrue(success, closed)
        success, history = clients[0].call("uncamp_get_status", project_path=str(self.root), include_previous_sessions=True)
        self.assertTrue(success, history)
        receipts = [r for s in history["previous_sessions"]["sessions"] for r in s["resources"]]
        self.assertEqual(len(receipts), 2)

    def test_empty_status_is_read_only_and_setup_hands_off_to_native_memory_assessment(self):
        sessions = self.root / ".uncamp/sessions"
        self.assertFalse(sessions.exists())
        status = self.ok("uncamp_get_status", include_previous_sessions=True)
        self.assertEqual(status["resources"], [])
        self.assertIn("empty records do not prove cleanliness", status["coverage"])
        self.assertIn("authorizes no cleanup", status["coverage"])
        self.assertFalse(sessions.exists())
        setup = self.ok("uncamp_setup_project", agent="claude")
        for phrase in ("native harness memories", "initial assessment", "Setup authorizes no cleanup", "fresh agent session"):
            self.assertIn(phrase, setup["next"])
        self.assertFalse(sessions.exists())
        instruction = self.client.initialized.get("instructions", "")
        self.assertIn("older project leftovers", instruction)
        self.assertIn("coverage gaps", instruction)

    @unittest.skipUnless(sys.platform == "darwin", "native macOS Trash")
    def test_native_macos_trash_verifies_destination(self):
        env = {k:v for k,v in self.env.items() if k != "UNCAMP_TRASH_ROOT"}
        client = MCP(env); self.addCleanup(client.close)
        target = self.root / ("native-trash-" + self.base.name + ".txt"); target.write_text("native fixture")
        success, measured = client.call("uncamp_inspect_path", **self.args, path=str(target)); self.assertTrue(success, measured)
        success, result = client.call("uncamp_move_to_trash", **self.args, path=str(target), expected_fingerprint=measured["fingerprint"], user_approval=f"Move this exact fixture {target} to Trash")
        self.assertTrue(success, result)
        self.assertFalse(target.exists())
        self.assertEqual(Path(result["trash_destination"]).read_text(), "native fixture")

    def test_linked_worktree_shares_memory_but_scopes_file_actions_to_its_checkout(self):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "initial"], check=True)
        linked = self.base / "linked"
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.ok("uncamp_list_memory")
        self.ok("uncamp_write_memory", name="shared.md", markdown="# Shared\n## After task\nStop.\n")
        read = self.ok("uncamp_read_memory", project_path=str(linked), name="shared.md")
        self.assertEqual(Path(read["path"]).parent, self.root / ".uncamp/memory")
        file = linked / "scratch.txt"; file.write_text("linked output")
        measured = self.ok("uncamp_inspect_path", project_path=str(linked), path="scratch.txt")
        self.assertEqual(Path(measured["path"]), file)
        self.ok("uncamp_move_to_trash", project_path=str(linked), path="scratch.txt", expected_fingerprint=measured["fingerprint"], user_approval=f"Move {file} to Trash")
        shared = self.ok("uncamp_inspect_path", project_path=str(linked), path=".uncamp/memory/shared.md")
        self.assertEqual(Path(shared["path"]), self.root / ".uncamp/memory/shared.md")
        self.ok("uncamp_move_to_trash", project_path=str(linked), path=shared["path"], expected_fingerprint=shared["fingerprint"], user_approval=f"Forget the exact shared note {shared['path']}")
        outside = self.root / "unrelated.txt"; outside.write_text("main source")
        self.refuses("uncamp_inspect_path", project_path=str(linked), path=str(outside))
        self.assertEqual(outside.read_text(), "main source")

    def test_evaluator_stdio_client_forwards_the_isolated_trash_destination(self):
        def operation(tool, **extra):
            result = subprocess.run(["node", str(REPO / "evals/e2e/mcp.mjs"), str(REPO / "dist/cli.js"), tool,
                                     json.dumps({"project_path": str(self.root), **extra})], env=self.env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for host in ("codex", "claude", "cursor"):
            operation("uncamp_setup_project", agent=host)
        operation("uncamp_remove_project")
        for name in ("AGENTS.local.md", "CLAUDE.local.md", "uncamp.mdc"):
            self.assertTrue((self.base / "trash" / name).is_file(), "MCP client dropped the evaluator's Trash destination: " + name)
        self.assertFalse((self.root / "AGENTS.local.md").exists())
        self.assertFalse((self.root / "CLAUDE.local.md").exists())
        self.assertFalse((self.root / ".cursor/rules/uncamp.mdc").exists())

    def test_opt_out_unconfigured_and_state_symlinks_fail_closed(self):
        (self.root / ".uncamp/opt-out").write_text("")
        self.refuses("uncamp_list_memory"); self.refuses("uncamp_note_resource", name="x", location="x")
        other = self.base / "other"; other.mkdir()
        self.refuses("uncamp_list_memory", project_path=str(other))
        outside = self.base / "outside"; outside.mkdir(); (other / ".uncamp").symlink_to(outside)
        self.refuses("uncamp_setup_project", project_path=str(other), agent="claude")
        self.assertEqual(list(outside.iterdir()), [])

if __name__ == "__main__": unittest.main()
