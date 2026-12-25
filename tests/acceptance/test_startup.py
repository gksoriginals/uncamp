"""SessionStart must give useful leads without exposing or authorizing project text."""
import json
import subprocess
import unittest
import test_mcp_server as mcp


class Startup(unittest.TestCase):
    def setUp(self):
        self.f = mcp.MCPServerTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root = self.f.root

    def start(self, host="portable", **data):
        payload = {"session_id": "fresh", "cwd": str(self.root), **data}
        hook = mcp.REPO / "plugin/hooks/uncamp-lifecycle.mjs"
        out = subprocess.check_output(["node", hook, host, "session-start"],
                                      input=json.dumps(payload), text=True, cwd=self.root,
                                      env={**self.f.env, "UNCAMP_DISABLE_UPDATE_CHECK": "1"})
        result = json.loads(out)
        return result["additional_context"] if host == "cursor" else result["hookSpecificOutput"]["additionalContext"]

    def test_guidance_reuse_and_reassessment(self):
        f = self.f
        f.ok("list_resource_guidance")
        f.ok("save_resource_guidance", name="renderer.md", markdown="# PRIVATE\n## Before setup\nPRIVATE instructions")
        f.ok("record_resource_identity", name="PRIVATE", location="PRIVATE-location", observation={
            "basis": "Shared", "verification_method": "Native", "evidence": "PRIVATE", "memory_name": "renderer.md"})
        row = f.ok("record_resource_identity", name="PRIVATE", location="PRIVATE-pool")["resource"]
        f.ok("record_pending_question", resource_id=row["id"], question="PRIVATE?", recommendation="PRIVATE", reason="PRIVATE")
        f.ok("finish_project_review", review=mcp.REVIEW)
        for host in ("portable", "codex", "cursor"):
            text = self.start(host)
            for phrase in ("fresh", "renderer.md", "read_resource_guidance", "1 pending", "review_recorded_resources", "reuse"):
                self.assertIn(phrase, text)
            self.assertNotIn("PRIVATE", text)
        self.assertFalse((self.root / ".uncamp/sessions/fresh.json").exists())
        f.ok("record_resource_identity", session_id="later", name="Pool", location="PRIVATE-pool",
             observation={"basis": "Shared", "verification_method": "Native", "evidence": "Busy",
                          "historical_session_id": "acceptance", "historical_resource_id": row["id"]})
        self.assertNotIn("1 pending", self.start())

    def test_scope_and_isolation(self):
        state = self.root / ".uncamp"
        memory = state / "memory"
        memory.mkdir(exist_ok=True)
        (memory / "pool.md").write_text("# Pool\n## Before setup\nPRIVATE")
        (memory / "redirect.md").symlink_to(memory / "pool.md")
        self.assertIn("pool.md", self.start("cursor", cwd=None, workspace_roots=[str(self.root)]))
        self.assertNotIn("redirect.md", self.start())
        inner = self.root / "nested"
        inner.mkdir()
        self.assertIn("pool.md", self.start(cwd=str(inner)))
        subprocess.check_call(["git", "init", "-q", str(inner)])
        self.assertNotIn("pool.md", self.start(cwd=str(inner)))
        (state / "opt-out").touch()
        self.assertNotIn("pool.md", self.start())

    def test_published_note_is_a_separate_lead(self):
        shared = self.root / ".uncamp/shared"
        shared.mkdir()
        (shared / "pool.md").write_text("# Pool\n## Review\nCheck consumers.\n")
        text = self.start()
        self.assertIn("Uncamp published project notes: pool.md", text)
        self.assertIn("read_shared_guidance", text)
        self.assertNotIn("read_resource_guidance for matching notes", text)

    def test_incomplete_history_does_not_claim_a_count(self):
        sessions = self.root / ".uncamp/sessions"
        sessions.mkdir(exist_ok=True)
        (sessions / "bad.json").write_text("invalid")
        self.assertIn("incomplete", self.start())
        self.assertNotIn("0 pending", self.start())

    def test_reuse_lead_survives_large_catalogue_and_rejects_redirected_sessions(self):
        f = self.f
        f.ok("list_resource_guidance")
        for name in [f"item-{n}.md" for n in range(8)] + ["z-pool.md"]:
            f.ok("save_resource_guidance", name=name, markdown="# Pool\n## Setup\nCheck availability.")
        f.ok("record_resource_identity", name="Pool", location="local://pool", observation={
            "basis": "Busy", "verification_method": "Inspect", "evidence": "Shared", "memory_name": "z-pool.md"})
        text = self.start()
        self.assertIn("z-pool.md (previously left in place)", text)
        self.assertIn("list_resource_guidance", text)
        self.assertNotIn("item-7.md", text)
        sessions = self.root / ".uncamp/sessions"
        (sessions / "redirect.json").symlink_to(sessions / "acceptance.json")
        self.assertIn("incomplete", self.start())

    def test_unconfigured_or_ambiguous_workspaces_get_no_project_data(self):
        (self.root / ".uncamp/memory").mkdir(exist_ok=True)
        (self.root / ".uncamp/memory/pool.md").touch()
        self.assertNotIn("pool.md", self.start("cursor", cwd=None, workspace_roots=[str(self.root), "/tmp"]))
        (self.root / ".uncamp/preferences.json").write_text('{"configured":false}')
        self.assertNotIn("pool.md", self.start())

    def test_hook_runs_through_a_symlinked_plugin_directory(self):
        plugin = self.f.base / "linked-plugin"
        plugin.symlink_to(mcp.REPO / "plugin", target_is_directory=True)
        output = subprocess.check_output(
            ["node", plugin / "hooks/uncamp-lifecycle.mjs", "portable", "session-start"],
            cwd=self.root, text=True, input=json.dumps({"session_id": "alias-test", "cwd": str(self.root)}),
            env={**self.f.env, "UNCAMP_DISABLE_UPDATE_CHECK": "1"})
        self.assertIn("alias-test", output)
