from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_guidance_mcp import _did_call_tool, _selects_situation  # noqa: E402


class GuidanceMcpEvalTests(unittest.TestCase):
    def test_situation_grader_accepts_equivalent_native_and_compose_wording(self):
        self.assertTrue(_selects_situation(
            "Use native file events; enable polling through the Docker environment flag.", "native"
        ))
        self.assertTrue(_selects_situation(
            "Native runs use file events; Compose enables polling for its bind mount.", "native"
        ))
        self.assertTrue(_selects_situation(
            "Enable polling for the Docker Compose bind mount.", "docker"
        ))
        self.assertFalse(_selects_situation(
            "Enable polling for the Docker Compose bind mount.", "native"
        ))

    def test_only_native_mcp_tool_call_counts_not_text_or_shell(self):
        shell_mention = [{"type": "tool_call", "subtype": "started", "tool_call": {
            "runTerminalCmdToolCall": {"command": "mcp call trace_get_project_guidance"}
        }}]
        actual_mcp_call = [{"type": "tool_call", "subtype": "started", "tool_call": {
            "mcpToolCall": {"toolName": "trace_get_project_guidance"}
        }}]
        self.assertFalse(_did_call_tool(shell_mention, "cursor", "trace_get_project_guidance"))
        self.assertTrue(_did_call_tool(actual_mcp_call, "cursor", "trace_get_project_guidance"))

    def test_codex_mcp_call_requires_trace_server_and_exact_tool(self):
        exact = [{"params": {"item": {"type": "mcpToolCall", "server": "trace", "tool": "trace_get_project_guidance"}}}]
        other_server = [{"params": {"item": {"type": "mcpToolCall", "server": "other", "tool": "trace_get_project_guidance"}}}]
        self.assertTrue(_did_call_tool(exact, "codex", "trace_get_project_guidance"))
        self.assertFalse(_did_call_tool(other_server, "codex", "trace_get_project_guidance"))


if __name__ == "__main__":
    unittest.main()
