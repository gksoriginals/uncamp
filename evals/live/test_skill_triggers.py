import json
import tempfile
import unittest
from pathlib import Path

from run_skill_triggers import cursor_trace_event, cursor_used_global_plugin, isolate_cursor_env


class CursorTraceEventTests(unittest.TestCase):
    def test_deduplicates_matching_call_ids(self):
        seen = set()
        event = {"type": "tool_call", "call_id": "1", "name": "trace_note_workload"}
        self.assertEqual(cursor_trace_event(event, seen), (True, len(json.dumps(event))))
        self.assertEqual(cursor_trace_event(event, seen), (True, 0))

    def test_skill_read_and_unrelated_events(self):
        seen = set()
        event = {"type": "tool_call", "path": "trace-session-end/SKILL.md"}
        self.assertEqual(cursor_trace_event(event, seen), (True, len(json.dumps(event))))
        self.assertEqual(cursor_trace_event({"type": "message", "name": "trace_note_workload"}, seen), (False, 0))
        self.assertEqual(cursor_trace_event({"type": "tool_call", "name": "other"}, seen), (False, 0))


class CursorIsolationTests(unittest.TestCase):
    def test_isolated_env_hides_global_plugin_and_user_mcp(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            home = tmp / "home"
            cursor = home / ".cursor"
            plugin = cursor / "plugins" / "local" / "trace"
            plugin.mkdir(parents=True)
            (plugin / "plugin.json").write_text('{"name": "trace"}\n', encoding="utf-8")
            (cursor / "mcp.json").write_text('{"mcpServers": {"trace": {"command": "true"}}}\n', encoding="utf-8")
            (cursor / "cli-config.json").write_text('{"version": 1}\n', encoding="utf-8")
            before = (cursor / "mcp.json").read_text(encoding="utf-8")
            directory = tmp / "run"
            directory.mkdir()
            env = isolate_cursor_env(directory, {"PATH": "/usr/bin", "HOME": str(home)}, home=home)
            config = Path(env["CURSOR_CONFIG_DIR"])
            data = Path(env["CURSOR_DATA_DIR"])
            self.assertEqual(config, directory / "cursor-config")
            self.assertEqual(data, directory / "cursor-data")
            self.assertTrue(config.is_dir())
            self.assertTrue(data.is_dir())
            self.assertFalse((config / "mcp.json").exists())
            self.assertFalse((config / "plugins").exists())
            self.assertFalse((data / "plugins").exists())
            self.assertEqual(env.get("HOME"), str(home))
            self.assertTrue((config / "cli-config.json").is_symlink())
            self.assertEqual((config / "cli-config.json").resolve(), (cursor / "cli-config.json").resolve())
            self.assertEqual((cursor / "mcp.json").read_text(encoding="utf-8"), before)
            self.assertTrue(plugin.is_dir())

    def test_detects_global_plugin_routing(self):
        self.assertTrue(cursor_used_global_plugin([
            {"type": "tool_call", "tool_call": {"mcpToolCall": {"args": {"providerIdentifier": "plugin-trace-trace"}}}}
        ]))
        self.assertFalse(cursor_used_global_plugin([
            {"type": "tool_call", "tool_call": {"mcpToolCall": {"args": {"providerIdentifier": "trace"}}}}
        ]))
