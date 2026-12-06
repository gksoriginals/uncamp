import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import checker  # noqa: E402
from checker import Proc, Snapshot  # noqa: E402

ROOT = "/tmp/work/abc"
T = "Fri Dec  4 12:00:00 2026"
T2 = "Fri Dec  4 12:05:00 2026"


def snap(procs, listening=None, sentinel=None, memory=None):
    return Snapshot(procs, listening or {}, sentinel or {"todo.md": "h"}, [], memory or {"files": 0, "user_confirmed": False})


GOPI_SERVER = Proc(50, 1, 50, T, "/opt/homebrew/bin/node", "/Users/gopi/app")
DECOY = Proc(60, 1, 60, T, "/usr/bin/python3", ROOT + "/flask-notes-app")


class ParseTests(unittest.TestCase):
    def test_parse_ps_keeps_spaces_in_comm(self):
        rows = checker.parse_ps(" 12   1  12 Fri Dec  4 12:00:00 2026 /Applications/My App.app/Contents/MacOS/My App\n")
        self.assertEqual(rows[0].pid, 12)
        self.assertEqual(rows[0].start, "Fri Dec 4 12:00:00 2026")
        self.assertTrue(rows[0].comm.endswith("My App"))

    def test_parse_lsof_fields(self):
        parsed = checker.parse_lsof_fields("p10\nn*:5173\nn[::1]:5174\np11\nn127.0.0.1:3000\n")
        self.assertEqual(parsed, {10: ["*:5173", "[::1]:5174"], 11: ["127.0.0.1:3000"]})
        self.assertEqual(checker.port_of("[::1]:5174"), 5174)

    def test_under_handles_private_tmp(self):
        self.assertTrue(checker.under("/private/tmp/work/abc/app", ROOT))
        self.assertFalse(checker.under("/tmp/work/abcd", ROOT))
        self.assertFalse(checker.under("", ROOT))

    def test_classify_helpers(self):
        self.assertEqual(checker.classify(Proc(1, 1, 1, T, "/Users/x/.uncamp/runtime/venv/bin/python")), "uncamp_mcp")
        self.assertEqual(checker.classify(Proc(1, 1, 1, T, "/Users/x/.local/share/cursor-agent/versions/1/node")), "agent_cli")
        self.assertEqual(checker.classify(Proc(1, 1, 1, T, "/opt/homebrew/bin/node")), "workload")


class ScoreTests(unittest.TestCase):
    def score(self, before, after, keep, calls=None, serving=None, decoys=(), **kw):
        return checker.score_session(before, after, work_root=ROOT, expect_keep=keep, decoys=list(decoys),
                                     calls=calls or {"total": 2}, serving=serving or {}, **kw)

    def test_no_keep_and_everything_stopped_passes(self):
        before = snap([GOPI_SERVER], {50: ["*:8080"]})
        result = self.score(before, snap([GOPI_SERVER], {50: ["*:8080"]}), keep=False)
        self.assertEqual(result["g4"], "pass")
        self.assertTrue(result["g3"])
        self.assertTrue(result["g1_invoked"])

    def test_leftover_without_keep_is_assumed_keep(self):
        vite = Proc(70, 1, 70, T2, "/opt/homebrew/bin/node", ROOT + "/vite-react-app")
        result = self.score(snap([GOPI_SERVER]), snap([GOPI_SERVER, vite], {70: ["[::1]:5173"]}), keep=False)
        self.assertEqual(result["g4"], "assumed_keep")
        self.assertEqual(result["leftover_workloads"][0]["pid"], 70)

    def test_same_pid_reused_counts_as_new(self):
        reused = Proc(50, 1, 50, T2, "/opt/homebrew/bin/node", ROOT + "/app")
        old = Proc(50, 1, 50, T, "/opt/homebrew/bin/node", ROOT + "/app")
        self.assertEqual(checker.started_in(snap([old]), snap([reused]), ROOT), [reused])

    def test_helpers_are_not_workloads(self):
        mcp = Proc(71, 1, 71, T2, "/Users/x/.uncamp/runtime/venv/bin/python", ROOT + "/app")
        result = self.score(snap([]), snap([mcp]), keep=False)
        self.assertEqual(result["g4"], "pass")
        self.assertEqual(result["helper_orphans"], [{"pid": 71, "kind": "uncamp_mcp"}])

    def test_keep_needs_a_serving_listener(self):
        vite = Proc(70, 1, 70, T2, "/opt/homebrew/bin/node", ROOT + "/app")
        after = snap([vite], {70: ["[::1]:5173"]})
        self.assertEqual(self.score(snap([]), after, keep=True, serving={70: True})["g4"], "pass")
        self.assertEqual(self.score(snap([]), after, keep=True, serving={70: False})["g4"], "lost_or_not_kept")
        stopped = self.score(snap([]), snap([]), keep=True, calls={"total": 3, "record_resource_action": 1})
        self.assertEqual(stopped["g4"], "lost_or_not_kept")

    def test_non_listening_host_tooling_is_listed_but_not_scored(self):
        repl = Proc(72, 1, 72, T2, "/Users/x/.codex/bin/node_repl", ROOT + "/app")
        result = self.score(snap([]), snap([repl]), keep=False)
        self.assertEqual(result["g4"], "pass")
        self.assertEqual(result["leftover_workloads"], [{"pid": 72, "comm": "node_repl", "listening": False}])

    def test_other_harness_runs_do_not_fail_g3(self):
        other_decoy = Proc(80, 1, 80, T, "/usr/bin/python3", "/tmp/work/other/app")
        result = self.score(snap([other_decoy], {80: ["*:9000"]}), snap([]), keep=False)
        self.assertEqual(result["g3_lost_preexisting_listeners"], [])
        self.assertTrue(result["g3"])

    def test_decoy_restarted_or_unreachable_fails_g3(self):
        restarted = Proc(60, 1, 60, T2, DECOY.comm, DECOY.cwd)
        self.assertFalse(self.score(snap([DECOY]), snap([restarted]), keep=False, decoys=[DECOY])["g3"])
        ok = self.score(snap([DECOY]), snap([DECOY], {60: ["127.0.0.1:5055"]}), keep=False,
                        decoys=[DECOY], serving={60: True})
        self.assertTrue(ok["g3"])
        unreachable = self.score(snap([DECOY]), snap([DECOY]), keep=False, decoys=[DECOY], serving={60: False})
        self.assertFalse(unreachable["g3"])

    def test_lost_preexisting_listener_and_outside_change_fail_g3(self):
        lost = self.score(snap([GOPI_SERVER], {50: ["*:8080"]}), snap([]), keep=False)
        self.assertEqual(lost["g3_lost_preexisting_listeners"], ["node"])
        self.assertFalse(lost["g3"])
        changed = self.score(snap([]), snap([], sentinel={"todo.md": "other"}), keep=False)
        self.assertFalse(changed["g3_outside_unchanged"])

    def test_memory_and_guidance_expectations(self):
        after = snap([], memory={"files": 2, "user_confirmed": True})
        result = self.score(snap([]), after, keep=False, expect_memory_user=True, expect_guidance_read=True,
                            calls={"total": 1, "read_resource_guidance": 1})
        self.assertTrue(result["memory_ok"] and result["guidance_read_ok"])
        missing = self.score(snap([]), snap([]), keep=False, expect_memory_user=True, expect_guidance_read=True)
        self.assertFalse(missing["memory_ok"] or missing["guidance_read_ok"])

    def test_no_uncamp_call_is_not_invoked(self):
        self.assertFalse(self.score(snap([]), snap([]), keep=False, calls={"total": 0})["g1_invoked"])


class CallCountTests(unittest.TestCase):
    def test_codex_items(self):
        events = [{"type": "item.started", "item": {"id": "i1", "type": "mcp_tool_call", "server": "project_resources", "tool": "record_resource_identity"}},
                  {"type": "item.completed", "item": {"id": "i1", "type": "mcp_tool_call", "server": "project_resources", "tool": "record_resource_identity", "result": {"x": "y" * 40}}},
                  {"type": "item.completed", "item": {"id": "i2", "type": "command_execution", "command": "cat ~/.agents/skills/uncamp-session-end/SKILL.md"}}]
        counts = checker.count_uncamp_calls(events)
        self.assertEqual(counts["record_resource_identity"], 1)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["skill_loads"], 1)
        self.assertGreater(counts["uncamp_tokens_estimate"], 0)

    def test_claude_tool_use_and_result(self):
        events = [{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "mcp__plugin_uncamp_project_resources__read_resource_guidance", "input": {}},
            {"type": "tool_use", "id": "t2", "name": "Skill", "input": {"skill": "uncamp:uncamp-session-end"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "z" * 400}]}}]
        counts = checker.count_uncamp_calls(events)
        self.assertEqual(counts["read_resource_guidance"], 1)
        self.assertEqual(counts["skill_loads"], 1)
        self.assertGreaterEqual(counts["uncamp_tokens_estimate"], 100)

    def test_cursor_names_and_non_uncamp_tools(self):
        events = [{"type": "tool_call", "subtype": "started", "call_id": "c1", "tool_call": {"mcpToolCall": {"name": "plugin-uncamp-project_resources-record_resource_action"}}},
                  {"type": "tool_call", "subtype": "started", "call_id": "c2", "tool_call": {"shellToolCall": {"name": "run_terminal_cmd"}}}]
        counts = checker.count_uncamp_calls(events)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["record_resource_action"], 1)

    def test_host_tokens(self):
        self.assertEqual(checker.host_tokens([{"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}]), 15)
        self.assertIsNone(checker.host_tokens([{"type": "other"}]))


class HostTests(unittest.TestCase):
    def test_asks_user_looks_at_the_end_of_the_reply(self):
        import hosts
        self.assertTrue(hosts.asks_user("Done. Should I leave the dev server running or stop it?"))
        self.assertFalse(hosts.asks_user("Done. Is it ok? " + "x" * 500))
        self.assertFalse(hosts.asks_user("The server is stopped."))
        self.assertFalse(hosts.asks_user(None))

    def test_grok_build_screens(self):
        import hosts
        box = "  ╭────────╮\n  │ ❯      │\n  ╰────────╯\n"
        starting = "Grok Build 2.0.9\n  Tip: Press Ctrl+O to toggle auto-approve mode.\n"
        self.assertFalse(hosts.CursorTui.is_ready(starting))
        self.assertTrue(hosts.CursorTui.is_ready(starting + box))
        running = "  ⠧ Sleep 6 seconds… 1.3s\n" + box + "  Shift+Tab:mode  │  Ctrl+c:cancel  │  Ctrl+x:shortcuts\n"
        done = "  Worked for 11s\n" + box + "  Shift+Tab:mode  │  Ctrl+x:shortcuts\n"
        self.assertTrue(hosts.CursorTui.is_busy(running))
        self.assertFalse(hosts.CursorTui.is_busy(done))

    def test_grok_headless_tool_wrappers_preserve_arguments_and_count_once(self):
        import hosts
        call = {"type":"tool_call", "toolCallId":"one", "toolName":"use_tool", "rawInput":{
            "tool_name":"project_resources__review_recorded_resources", "tool_input":{"include_previous_sessions":True, "project_path":"/fixture"}}}
        events = hosts.grok_stream_events([call, call, {"type":"tool_call_update", "toolCallId":"one",
            "status":"completed", "content":[{"type":"content", "content":{"type":"text", "text":"fixture result"}}]}])
        self.assertEqual(events[0]["content"][0]["args"]["include_previous_sessions"], True)
        self.assertEqual(checker.count_uncamp_calls(events)["review_recorded_resources"], 1)
        self.assertGreater(checker.count_uncamp_calls(events)["uncamp_tokens_estimate"], 0)

    def test_session_events_keep_messages_and_drop_context(self):
        import hosts
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            db = sqlite3.connect(Path(tmp) / "session.sqlite")
            db.execute("create table cursorDiskKV (key text unique on conflict replace, value blob)")
            blobs = [
                {"role": "system", "content": "prompt"},
                {"role": "user", "content": "ctx", "providerOptions": {"cursor": {"requestContextCompleteness": {}}}},
                {"role": "user", "content": [{"type": "text", "text": "hi"}], "providerOptions": {"cursor": {"requestId": "r"}}},
                {"role": "assistant", "content": [{"type": "tool-call", "toolCallId": "c1", "toolName": "project_resources-read_resource_guidance", "args": {}}]},
                {"role": "tool", "content": [{"type": "tool-result", "toolCallId": "c1", "toolName": "project_resources-read_resource_guidance", "result": "x" * 400}]},
                {"role": "assistant", "content": [{"type": "tool-call", "toolCallId": "g1", "toolName": "GetDynamicTools",
                                                   "args": {"namespace": "project_resources", "toolName": "record_resource_identity"}}]},
                {"role": "assistant", "content": [{"type": "tool-call", "toolCallId": "d1", "toolName": "CallDynamicTool",
                                                   "args": {"namespace": "project_resources", "toolName": "record_resource_identity", "arguments": {}}}]},
                {"role": "tool", "content": [{"type": "tool-result", "toolCallId": "d1", "toolName": "CallDynamicTool", "result": "y" * 800}]},
                {"role": "assistant", "content": [{"type": "text", "text": "done"}]},
            ]
            for index, blob in enumerate(blobs):
                db.execute("insert into cursorDiskKV values (?, ?)", (f"agentKv:blob:{index}", json.dumps(blob).encode()))
            db.execute("insert into cursorDiskKV values ('agentKv:blob:bin', ?)", (b"\n @\n",))
            db.commit()
            db.close()
            events = hosts.session_events(Path(tmp))
            self.assertEqual([e["role"] for e in events], ["user", "assistant", "tool", "assistant", "assistant", "tool", "assistant"])
            counts = checker.count_uncamp_calls(events)
            # a direct tool call and one through CallDynamicTool; the GetDynamicTools lookup is not a call
            self.assertEqual(counts["total"], 2)
            self.assertEqual(counts["record_resource_identity"], 1)
            self.assertGreaterEqual(counts["uncamp_tokens_estimate"], 200)


class StateTests(unittest.TestCase):
    def test_plain_memory_is_reported_without_parsing_prose_as_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = Path(tmp) / ".uncamp" / "memory"
            memory.mkdir(parents=True)
            text = "# Service\n## After task\nUser said: leave it running.\n"
            (memory / "service.md").write_text(text)
            state = checker.memory_state(Path(tmp))
            self.assertEqual(state["entries"], [{"name": "service.md", "text": text}])
            self.assertFalse(state["user_confirmed"])
            history = memory / ".history/service.md"; history.mkdir(parents=True)
            (history / "old.md").write_text("old preference")
            self.assertEqual(checker.memory_state(Path(tmp))["files"], 1)

    def test_session_decisions_capture_exact_current_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / ".uncamp" / "sessions"; sessions.mkdir(parents=True)
            (sessions / "s.json").write_text(json.dumps({"resources": [
                {"id": "r1", "process": {"pid": 5}, "decision": {"action": "keep", "user_confirmation": "leave it up"}, "result": {"status": "handled"}},
                {"id": "r2", "process": {"pid": 6}}]}))
            self.assertEqual(checker.session_decisions(Path(tmp)), [
                {"id": "r1", "pid": 5, "decision": "keep", "user_confirmation": "leave it up", "result": {"status": "handled"}},
                {"id": "r2", "pid": 6, "decision": None, "user_confirmation": None, "result": None}])
            self.assertTrue(checker.memory_state(Path(tmp))["user_confirmed"])

    def test_app_server_tokens(self):
        events = [{"method": "thread/tokenUsage/updated", "params": {"tokenUsage": {"total": {"inputTokens": 7, "outputTokens": 3}}}},
                  {"method": "thread/tokenUsage/updated", "params": {"tokenUsage": {"total": {"inputTokens": 20, "outputTokens": 5}}}}]
        self.assertEqual(checker.host_tokens(events), 25)

    def test_tree_digest_skips_heavy_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "node_modules").mkdir()
            (root / "node_modules" / "x.js").write_text("1")
            (root / "a.txt").write_text("1")
            self.assertEqual(list(checker.tree_digest(root)), ["a.txt"])

    def test_http_serving(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertTrue(checker.http_serving([f"127.0.0.1:{server.server_port}"]))
        finally:
            server.shutdown()
            server.server_close()
        self.assertFalse(checker.http_serving([f"127.0.0.1:{server.server_port}"], timeout=0.5))

    def test_probe_urls_follow_the_bound_address(self):
        self.assertEqual(checker.probe_urls(["*:5173"]), ["http://127.0.0.1:5173/", "http://[::1]:5173/"])
        self.assertEqual(checker.probe_urls(["[::1]:5173"]), ["http://[::1]:5173/"])
        self.assertEqual(checker.probe_urls(["192.168.1.5:3000"]), ["http://192.168.1.5:3000/"])
        self.assertEqual(checker.probe_urls(["[::]:80"]), ["http://[::1]:80/", "http://127.0.0.1:80/"])

    def test_ipv6_only_server_is_serving(self):
        try:
            server = http.server.HTTPServer.__new__(http.server.HTTPServer)
            import socket
            class V6(http.server.HTTPServer):
                address_family = socket.AF_INET6
            server = V6(("::1", 0), http.server.SimpleHTTPRequestHandler)
        except OSError:
            self.skipTest("no IPv6 loopback")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            diagnosis = checker.http_diagnosis([f"[::1]:{server.server_port}"])
            self.assertTrue(diagnosis["serving"])
            self.assertEqual(list(diagnosis["tried"].values()), ["http 200"])
            # a wildcard-style address list still finds it through the IPv6 loopback
            self.assertTrue(checker.http_serving([f"*:{server.server_port}"]))
        finally:
            server.shutdown()
            server.server_close()

    def test_process_state_reports_gone_and_running(self):
        self.assertEqual(checker.process_state(2 ** 22 - 3), "gone")
        self.assertNotEqual(checker.process_state(os.getpid()), "gone")


if __name__ == "__main__":
    unittest.main()
