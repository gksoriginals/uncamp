from __future__ import annotations

import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "cli"))

from trace_runtime import cli_contract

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
SYNC_SPEC = importlib.util.spec_from_file_location("trace_sync_rules", REPO / "scripts" / "sync_rules.py")
sync_rules = importlib.util.module_from_spec(SYNC_SPEC)
assert SYNC_SPEC and SYNC_SPEC.loader
SYNC_SPEC.loader.exec_module(sync_rules)


def blocks(text: str) -> list[str]:
    return [match.strip() for match in RULE_BLOCK.findall(text)]


class HostRuleAlignmentTests(unittest.TestCase):
    def test_all_generated_rule_inputs_are_current(self) -> None:
        self.assertEqual(sync_rules.drifted_files(), {})

    def test_generator_collapses_duplicate_managed_blocks(self) -> None:
        canonical = sync_rules.rule_block("Canonical policy")
        text = f"# Project\n\n{canonical}\n\n{canonical}\n"
        result = sync_rules.normalize_managed_blocks(text, canonical)
        self.assertEqual(result.count("<!-- trace-rule:start"), 1)
        self.assertIn("# Project", result)
        self.assertIn("Canonical policy", result)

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

    def test_global_claude_and_codex_rules_install_from_the_canonical_policy(self) -> None:
        canonical = read("agent-rules/project-rule.md").strip()
        self.assertEqual(cli_contract.RULE_TEXT, canonical)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for relative in (".claude/CLAUDE.md", ".codex/AGENTS.md"):
                target = home / relative
                cli_contract.upsert_rule(target)
                with self.subTest(relative=relative):
                    self.assertEqual(blocks(target.read_text(encoding="utf-8")), [canonical])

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
