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


class MCPConfigTests(unittest.TestCase):
    def test_cursor_add_is_idempotent_and_uninstall_preserves_other_servers(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".cursor/mcp.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"mcpServers":{"other":{"url":"https://example.test/mcp"}}}), encoding="utf-8")
            with patch("trace_runtime.mcp_config.shutil.which", return_value="/opt/homebrew/bin/uv"):
                self.assertIn("configured", configure("cursor", home))
                self.assertIn("already configured", configure("cursor", home))
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertIn("trace_runtime.mcp_server", data["mcpServers"]["trace"]["args"])
                self.assertEqual(data["mcpServers"]["trace"]["env"]["UV_CACHE_DIR"],
                                 str(home / "Library/Caches/Trace/uv"))
                self.assertEqual(data["mcpServers"]["trace"]["env"]["UV_PYTHON_PREFERENCE"],
                                 "only-managed")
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
            with patch("trace_runtime.mcp_config.shutil.which", return_value="/usr/bin/uv"):
                self.assertIn("already in use", configure("cursor", home))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_codex_add_remove_preserves_existing_toml_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".codex/config.toml"
            path.parent.mkdir()
            initial = '[mcp_servers.other]\nurl = "https://example.test/mcp"\n\n[features]\nfoo = true\n'
            path.write_text(initial, encoding="utf-8")
            with patch("trace_runtime.mcp_config.shutil.which", return_value="/opt/homebrew/bin/uv"):
                self.assertIn("configured", configure("codex", home))
                first = path.read_text(encoding="utf-8")
                self.assertIn("already configured", configure("codex", home))
                self.assertEqual(path.read_text(encoding="utf-8"), first)
                parsed = tomllib.loads(first)
                self.assertIn("trace_runtime.mcp_server", parsed["mcp_servers"]["trace"]["args"])
                self.assertEqual(parsed["mcp_servers"]["trace"]["env"]["UV_PYTHON_PREFERENCE"],
                                 "only-managed")
                self.assertIn("removed", remove("codex", home))
            final = path.read_text(encoding="utf-8")
            self.assertEqual(tomllib.loads(final), tomllib.loads(initial))

    def test_claude_add_remove_preserves_existing_user_config(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / ".claude.json"
            original = {"theme": "dark", "projects": {"/work/project": {"hasTrustDialogAccepted": True}}}
            path.write_text(json.dumps(original), encoding="utf-8")
            with patch("trace_runtime.mcp_config.shutil.which", return_value="/opt/homebrew/bin/uv"):
                self.assertIn("configured", configure("claude", home))
                first = json.loads(path.read_text(encoding="utf-8"))
                self.assertIn("trace_runtime.mcp_server", first["mcpServers"]["trace"]["args"])
                self.assertEqual(first["mcpServers"]["trace"]["env"]["UV_PYTHON_PREFERENCE"],
                                 "only-managed")
                self.assertIn("already configured", configure("claude", home))
                self.assertIn("removed", remove("claude", home))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_uv_missing_fails_install_and_does_not_write_host_config(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            with patch("trace_runtime.mcp_config.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "requires uv"):
                    configure("codex", home)
            self.assertFalse((home / ".codex/config.toml").exists())


if __name__ == "__main__":
    unittest.main()
