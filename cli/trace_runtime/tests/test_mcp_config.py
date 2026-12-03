from __future__ import annotations

import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.mcp_config import configure, remove
from trace_runtime.runtime_env import install_runtime, runtime_dir, runtime_python


class MCPConfigTests(unittest.TestCase):
    def test_cursor_add_is_idempotent_and_uninstall_preserves_other_servers(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".cursor/mcp.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"mcpServers":{"other":{"url":"https://example.test/mcp"}}}), encoding="utf-8")
            self.assertIn("configured", configure("cursor", home))
            self.assertIn("already configured", configure("cursor", home))
            server = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["trace"]
            # Every host runs the one shared runtime; nothing is resolved on each start.
            self.assertEqual(server, {"command": str(runtime_python(home)),
                                      "args": ["-m", "trace_runtime.mcp_server"],
                                      "env": {"PYTHONPATH": str(runtime_dir(home))}})
            self.assertIn("removed", remove("cursor", home))
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["mcpServers"], {"other":{"url":"https://example.test/mcp"}})

    def test_cursor_does_not_overwrite_a_preexisting_trace_server(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".cursor/mcp.json"
            path.parent.mkdir()
            original = {"mcpServers":{"trace":{"url":"https://custom.test/mcp"}}}
            path.write_text(json.dumps(original), encoding="utf-8")
            self.assertIn("already in use", configure("cursor", home))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_codex_add_remove_preserves_existing_toml_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".codex/config.toml"
            path.parent.mkdir()
            initial = '[mcp_servers.other]\nurl = "https://example.test/mcp"\n\n[features]\nfoo = true\n'
            path.write_text(initial, encoding="utf-8")
            self.assertIn("configured", configure("codex", home))
            first = path.read_text(encoding="utf-8")
            self.assertIn("already configured", configure("codex", home))
            self.assertEqual(path.read_text(encoding="utf-8"), first)
            parsed = tomllib.loads(first)
            self.assertEqual(parsed["mcp_servers"]["trace"]["command"], str(runtime_python(home)))
            self.assertIn("removed", remove("codex", home))
            self.assertEqual(tomllib.loads(path.read_text(encoding="utf-8")), tomllib.loads(initial))

    def test_codex_replaces_an_entry_whose_env_is_a_subtable(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".codex/config.toml"
            path.parent.mkdir()
            path.write_text('[mcp_servers.trace]\ncommand = "/x/uv"\nargs = ["run", "trace_runtime.mcp_server"]\n\n'
                            f'[mcp_servers.trace.env]\nPYTHONPATH = "{home / ".agents/skills"}"\n\n'
                            '[mcp_servers.other]\ncommand = "other"\n', encoding="utf-8")
            self.assertIn("configured", configure("codex", home))
            parsed = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["mcp_servers"]["trace"]["command"], str(runtime_python(home)))
            self.assertEqual(parsed["mcp_servers"]["other"], {"command": "other"})
            self.assertIn("removed", remove("codex", home))
            self.assertNotIn("trace", tomllib.loads(path.read_text(encoding="utf-8"))["mcp_servers"])

    def test_pre_runtime_entry_is_still_recognised_as_trace_owned(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".cursor/mcp.json"
            path.parent.mkdir()
            legacy = {"command": "/x/uv", "args": ["run", "-m", "trace_runtime.mcp_server"],
                      "env": {"PYTHONPATH": str(home / ".cursor/skills")}}
            path.write_text(json.dumps({"mcpServers": {"trace": legacy}}), encoding="utf-8")
            self.assertIn("configured", configure("cursor", home))
            self.assertEqual(json.loads(path.read_text())["mcpServers"]["trace"]["command"], str(runtime_python(home)))

    def test_claude_mcp_comes_from_the_plugin_and_legacy_entry_is_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".claude.json"
            original = {"theme": "dark", "projects": {"/work/project": {"hasTrustDialogAccepted": True}}}
            legacy = {"command": "/x/uv", "args": ["run", "-m", "trace_runtime.mcp_server"],
                      "env": {"PYTHONPATH": str(home / ".claude/skills")}}
            path.write_text(json.dumps({**original, "mcpServers": {"trace": legacy}}), encoding="utf-8")
            self.assertIn("plugin", configure("claude", home))
            self.assertIn("removed", remove("claude", home))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_runtime_ships_what_the_server_reads(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            install_runtime(home, Path(__file__).resolve().parents[1])
            package = runtime_dir(home) / "trace_runtime"
            # trace_setup_project reads the project rule; host profiles read the package manifest.
            self.assertTrue((package / "agent-rules" / "project-rule.md").is_file())
            self.assertTrue((package / "trace-install.json").is_file())
            self.assertTrue((package / "mcp_server.py").is_file())
            source = json.loads((package / "INSTALL-MANIFEST.json").read_text())["source"]
            self.assertTrue((Path(source) / "scripts" / "install_project.py").is_file())
            self.assertFalse((package / "tests").exists())
            self.assertFalse((package / "scripts" / "record.py").exists())

    def test_uv_missing_fails_runtime_install(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            with patch("trace_runtime.runtime_env.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "requires uv"):
                    install_runtime(home, Path(__file__).resolve().parents[1])
            self.assertFalse(runtime_python(home).exists())


if __name__ == "__main__":
    unittest.main()
