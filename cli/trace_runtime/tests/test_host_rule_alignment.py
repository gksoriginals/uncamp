from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LEGACY = "Resources present in the task baseline are not task-owned; leave them alone unless the user explicitly directs that exact change."
REQUIRED = (
    "Research can establish a recommendation, not permission.",
    "explicit yes for the exact action",
    "“Would retire”",
)
RULE_BLOCK = re.compile(
    r"<!-- trace-rule:start(?: v=[^>]*)? -->(.*?)<!-- trace-rule:end -->", re.S
)


def read(relative: str) -> str:
    return (REPO / relative).read_text(encoding="utf-8")


INSTALL_SPEC = importlib.util.spec_from_file_location("trace_install_project", REPO / "scripts" / "install_project.py")
installer = importlib.util.module_from_spec(INSTALL_SPEC)
assert INSTALL_SPEC and INSTALL_SPEC.loader
INSTALL_SPEC.loader.exec_module(installer)


def blocks(text: str) -> list[str]:
    return [match.strip() for match in RULE_BLOCK.findall(text)]


class HostRuleAlignmentTests(unittest.TestCase):
    def test_project_rule_mirrors_match_canonical_source(self) -> None:
        canonical = read("agent-rules/project-rule.md").strip()
        for relative in (
            ".agents/skills/trace_runtime/agent-rules/project-rule.md",
            ".agents/plugins/trace/skills/trace_runtime/agent-rules/project-rule.md",
        ):
            with self.subTest(relative=relative):
                self.assertEqual(read(relative).strip(), canonical)

    def test_generated_project_surfaces_use_the_canonical_rule(self) -> None:
        canonical = read("agent-rules/project-rule.md").strip()
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            installer.install_rules(project)
            installer.install_local_rules(project, {"claude"})
            for relative in (
                "AGENTS.md",
                "CLAUDE.md",
                "CLAUDE.local.md",
                ".cursor/rules/trace.mdc",
                ".claude/rules/trace.md",
            ):
                with self.subTest(relative=relative):
                    found = blocks((project / relative).read_text(encoding="utf-8"))
                    self.assertTrue(found)
                    self.assertEqual(found[0], canonical)
                    for block in found[1:]:
                        for phrase in ("user explicitly says yes to the exact action", "Would retire"):
                            self.assertIn(phrase, block)

    def test_installed_host_rules_agree_on_user_directed_baseline_policy(self) -> None:
        sources = (
            "agent-rules/project-rule.md",
            "plugins/trace/hosts/rules-src/agents-plugin.md",
            "plugins/trace/hosts/rules-src/project-cursor.mdc",
            ".agents/plugins/trace/rules/AGENTS.md",
            ".agents/plugins/trace/skills/trace_runtime/agent-rules/project-rule.md",
            ".agents/skills/trace_runtime/agent-rules/project-rule.md",
        )
        for relative in sources:
            text = read(relative)
            with self.subTest(relative=relative):
                for phrase in REQUIRED:
                    self.assertIn(phrase, text)
                self.assertIn(LEGACY, text)


if __name__ == "__main__":
    unittest.main()
