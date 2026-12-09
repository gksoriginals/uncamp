"""Black-box checks of the uncamp CLI: install/uninstall for Claude Code, Codex and Cursor in a throwaway HOME,
and strict rejection of removed project subcommands. Runs the built CLI (node dist/cli.js) or $UNCAMP_CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent)); import fake_host_tools  # noqa: E402

HOSTS = ("codex", "claude", "cursor")
SKILLS = ("uncamp", "uncamp-session-end", "uncamp-memory-writer", "uncamp-hygienic-setup")
SKILL_ROOTS = {"codex": ".agents/skills", "claude": ".claude/skills", "cursor": ".cursor/skills"}
OLD_TOOL_NAMES = ("trace_note_workload", "trace_finish_session", "trace_record_resource_decision")


def uncamp_command() -> list[str]:
    override = os.environ.get("UNCAMP_CLI")
    return override.split() if override else ["node", str(REPO / "dist" / "cli.js")]


def snapshot(home: Path) -> dict[str, bytes]:
    return {str(p.relative_to(home)): p.read_bytes() for p in sorted(home.rglob("*")) if p.is_file()}


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        self.calls = Path(self.temp.name) / "codex-calls"
        fake_codex = Path(self.temp.name) / "codex"
        fake_codex.write_text(f'#!{sys.executable}\nimport sys\nopen({str(self.calls)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")\n'
                              'print("codex-cli 0.0.0") if sys.argv[1:2] == ["--version"] else None\n')
        fake_codex.chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.home), "UNCAMP_HOME": str(self.home / ".uncamp"),
                    "UNCAMP_CLAUDE_CLI": str(fake_host_tools.BIN / "claude"), "UNCAMP_CODEX_CLI": str(fake_codex)}
        self.env.pop("CODEX_HOME", None)
        # The user's own settings, which install and uninstall must leave alone.
        (self.home / ".codex").mkdir()
        (self.home / ".codex/config.toml").write_text('model = "x"\n\n[mcp_servers.other]\ncommand = "other"\n')
        (self.home / ".cursor").mkdir()
        (self.home / ".cursor/mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "other"}}}))
        (self.home / ".claude").mkdir()
        (self.home / ".claude/settings.json").write_text(json.dumps({"theme": "dark"}))
        # The user's own skills in every skill root uncamp shares.
        for root in SKILL_ROOTS.values():
            mine = self.home / root / "my-own-skill"
            mine.mkdir(parents=True)
            (mine / "SKILL.md").write_text("mine\n")

    def run_cli(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run([*uncamp_command(), *args], env=self.env, text=True, capture_output=True, timeout=180)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result

    def test_version_and_help(self):
        version = json.loads((REPO / "package.json").read_text())["version"]
        self.assertIn(version, self.run_cli("--version").stdout)
        help_text = self.run_cli("--help").stdout
        for command in ("install", "uninstall", "mcp"):
            self.assertIn(command, help_text)

    def test_dry_run_leaves_home_unchanged(self):
        before = snapshot(self.home)
        result = self.run_cli("install", "--host", ",".join(HOSTS), "--dry-run")
        self.assertEqual(json.loads(result.stdout)["status"], "dry-run")
        self.assertEqual(snapshot(self.home), before)

    def test_unsupported_host_is_refused(self):
        result = self.run_cli("install", "--host", "gemini", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.home / ".uncamp").exists())

    def test_install_registers_all_three_hosts_and_uninstall_removes_only_uncamp(self):
        before = snapshot(self.home)
        installation = json.loads(self.run_cli("install", "--host", ",".join(HOSTS)).stdout)
        self.assertTrue(installation["next"].startswith("🏕️"))
        self.assertIn("fresh agent session", installation["next"])
        self.assertIn("dormant ones", installation["next"])
        self.assertIn("inline review table", installation["next"])
        self.assertIn("already-open chat", installation["next"])
        runtime_cli = self.home / ".uncamp/runtime/dist/cli.js"
        self.assertTrue(runtime_cli.is_file())
        self.assertTrue((self.home / ".uncamp/install-manifest.json").is_file())
        installed = subprocess.run(["node", str(runtime_cli), "--version"], env=self.env, text=True, capture_output=True)
        self.assertEqual(installed.returncode, 0, installed.stderr)

        market = self.home / ".uncamp-plugins/marketplace"
        codex = tomllib.loads((self.home / ".codex/config.toml").read_text())
        self.assertEqual(codex["model"], "x")
        self.assertIn("other", codex["mcp_servers"])
        self.assertNotIn("uncamp", codex["mcp_servers"])  # the plugin brings the MCP server
        calls = self.calls.read_text().splitlines()
        self.assertIn(f"plugin marketplace add {market}", calls)
        self.assertIn("plugin add uncamp@uncamp-local", calls)
        self.assertTrue((market / ".agents/plugins/marketplace.json").is_file())

        cursor = json.loads((self.home / ".cursor/mcp.json").read_text())["mcpServers"]
        self.assertIn("other", cursor)
        self.assertEqual(cursor["project_resources"]["args"][-2:], [str(runtime_cli), "mcp"])
        cursor_plugin_root = self.home / ".cursor/plugins/local/uncamp"
        cursor_plugin = json.loads((cursor_plugin_root / ".cursor-plugin/plugin.json").read_text())
        self.assertEqual(cursor_plugin["rules"], "./rules")
        self.assertNotIn("mcpServers", cursor_plugin)
        self.assertTrue((cursor_plugin_root / "rules/uncamp.mdc").is_file())
        self.assertFalse((cursor_plugin_root / "skills").exists())

        claude = json.loads((self.home / ".claude/settings.json").read_text())
        self.assertEqual(claude["theme"], "dark")
        self.assertTrue(claude["enabledPlugins"]["uncamp@uncamp-local"])
        self.assertIn("uncamp-local", claude["extraKnownMarketplaces"])
        self.assertTrue((market / ".claude-plugin/marketplace.json").is_file())
        for manifest in (".claude-plugin", ".codex-plugin", ".cursor-plugin"):
            self.assertTrue((market / "plugin" / manifest / "plugin.json").is_file(), manifest)
        local_mcp = json.loads((market / "plugin/.mcp.json").read_text())["mcpServers"]["project_resources"]
        self.assertEqual(local_mcp["args"], [str(runtime_cli), "mcp"])

        # Skills: the plugin carries them for Claude Code and Codex; Cursor gets home-folder copies.
        for skill in SKILLS:
            text = (market / "plugin/skills" / skill / "SKILL.md").read_text()
            for old in OLD_TOOL_NAMES:
                self.assertNotIn(old, text, skill)
            self.assertTrue((self.home / SKILL_ROOTS["cursor"] / skill / "SKILL.md").is_file(), skill)
            for host in ("claude", "codex"):
                self.assertFalse((self.home / SKILL_ROOTS[host] / skill).exists(), f"{host} {skill}")
        self.assertIn("finish_project_review", (market / "plugin/skills/uncamp-session-end/SKILL.md").read_text())

        rule = (REPO / "rules" / "project-rule.md").read_text().strip()
        for relative in (".codex/AGENTS.md", ".claude/CLAUDE.md", ".cursor/rules/uncamp.mdc"):
            self.assertIn(rule.splitlines()[0], (self.home / relative).read_text(), relative)
        self.assertFalse((self.home / "AGENTS.md").exists())

        # Installing twice is a no-op, not a duplicate, and refreshes the runtime from the current build.
        (self.home / ".uncamp/runtime/dist/cli.js").write_text("stale")
        self.run_cli("install", "--host", ",".join(HOSTS))
        self.assertEqual((self.home / ".codex/config.toml").read_text().count("[mcp_servers.uncamp]"), 0)
        self.assertNotEqual((self.home / ".uncamp/runtime/dist/cli.js").read_text(), "stale")
        self.assertEqual((self.home / ".codex/AGENTS.md").read_text().count("uncamp-rule:start"), 1)

        caches = (".codex/plugins/cache/uncamp-local", ".claude/plugins/cache/uncamp-local")
        for relative in caches:
            (self.home / relative).mkdir(parents=True)
            (self.home / relative / "cached.txt").write_text("retained")
        paths = (".uncamp/runtime", ".uncamp-plugins/marketplace", ".cursor/rules/uncamp.mdc",
                 ".cursor/plugins/local/uncamp", *caches, *(f"{SKILL_ROOTS['cursor']}/{skill}" for skill in SKILLS))
        dry_run = self.run_cli("uninstall", "--dry-run")
        for relative in paths:
            self.assertIn(f"would leave in place: {self.home / relative}", dry_run.stdout)
        result = self.run_cli("uninstall", "--host", ",".join(HOSTS))
        for relative in paths:
            self.assertTrue((self.home / relative).exists(), relative)
            self.assertIn(f"left in place (move to Trash yourself or ask your agent): {self.home / relative}", result.stdout)
        manifest = json.loads((self.home / ".uncamp/install-manifest.json").read_text())
        self.assertEqual(manifest["hosts"], [])
        self.assertEqual(manifest["created"], [])
        self.assertIn("install-manifest.json (now empty)", result.stdout)
        again = self.run_cli("uninstall", "--host", ",".join(HOSTS)).stdout
        self.assertNotIn("install-manifest.json", again)
        self.assertNotIn(".uncamp/runtime", again)
        calls = self.calls.read_text().splitlines()
        self.assertIn("plugin remove uncamp@uncamp-local", calls)
        self.assertIn("plugin marketplace remove uncamp-local", calls)
        codex = tomllib.loads((self.home / ".codex/config.toml").read_text())
        self.assertNotIn("uncamp", codex.get("mcp_servers", {}))
        self.assertNotIn("uncamp@uncamp-local", codex.get("plugins", {}))
        self.assertEqual(codex["mcp_servers"]["other"], {"command": "other"})
        self.assertEqual(json.loads((self.home / ".cursor/mcp.json").read_text())["mcpServers"], {"other": {"command": "other"}})
        claude = json.loads((self.home / ".claude/settings.json").read_text())
        self.assertNotIn("uncamp@uncamp-local", claude.get("enabledPlugins", {}))
        self.assertEqual(claude["theme"], "dark")
        for relative in (".codex/AGENTS.md", ".claude/CLAUDE.md"):
            path = self.home / relative
            self.assertTrue(not path.exists() or "uncamp-rule:start" not in path.read_text(), relative)
        for root in SKILL_ROOTS.values():
            self.assertEqual((self.home / root / "my-own-skill" / "SKILL.md").read_text(), "mine\n", root)
        # User files survive byte for byte (modulo uncamp's own backups).
        after = snapshot(self.home)
        for name, data in before.items():
            if name.endswith("config.toml"):
                continue  # TOML may be reformatted; checked semantically above
            if name in after:
                self.assertEqual(json.loads(after[name]) if name.endswith(".json") else after[name],
                                 json.loads(data) if name.endswith(".json") else data, name)

    def test_install_works_when_dependencies_are_hoisted_beside_the_package(self):
        # `npx uncamp install` runs the package from <cache>/node_modules/uncamp with its dependencies beside it.
        hoisted = Path(self.temp.name) / "npx" / "node_modules"
        package = hoisted / "uncamp"
        package.mkdir(parents=True)
        for name in ("dist", "rules", "plugin"):
            shutil.copytree(REPO / name, package / name, ignore=shutil.ignore_patterns("test", "__pycache__"))
        shutil.copy(REPO / "package.json", package / "package.json")
        for entry in (REPO / "node_modules").iterdir():
            if entry.name not in (".bin", "typescript", "@types", ".package-lock.json"):
                (shutil.copytree if entry.is_dir() else shutil.copy)(entry, hoisted / entry.name)
        result = subprocess.run(["node", str(package / "dist" / "cli.js"), "install", "--host", "cursor"], env=self.env,
                                text=True, capture_output=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        runtime = self.home / ".uncamp" / "runtime"
        self.assertTrue((runtime / "node_modules" / "zod").is_dir())
        self.assertFalse((runtime / "node_modules" / "uncamp").exists())
        version = subprocess.run(["node", str(runtime / "dist" / "cli.js"), "--version"], text=True, capture_output=True)
        self.assertEqual(version.returncode, 0, version.stderr)

    def test_help_for_every_command_changes_nothing(self):
        before = snapshot(self.home)
        for words in (["install"], ["uninstall"], ["mcp"]):
            for flag in ("--help", "-h"):
                result = self.run_cli(*words, flag)
                self.assertTrue(result.stdout.startswith("uncamp " + " ".join(words)), (words, result.stdout))
        self.assertIn("Commands:", self.run_cli("--help").stdout)
        self.assertIn("Commands:", self.run_cli().stdout)
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.home / ".uncamp").exists())

    def test_unknown_flags_and_bad_lines_are_rejected_without_installing(self):
        before = snapshot(self.home)
        for line in (["install", "--bogus"], ["install", "--hots", "cursor"], ["install", "--host"],
                     ["install", "--host", "--dry-run"], ["install", "extra"], ["uninstall", "--yes"],
                     ["mcp", "--x"], ["project", "setup", str(self.home)], ["frobnicate"]):
            result = self.run_cli(*line, check=False)
            self.assertEqual(result.returncode, 2, (line, result.stdout, result.stderr))
            self.assertEqual(result.stdout, "", line)
            self.assertIn("uncamp:", result.stderr)
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.home / ".uncamp").exists())

    def test_removed_project_commands_are_rejected(self):
        before = snapshot(self.home)
        for sub in ("register", "setup", "remove"):
            result = self.run_cli("project", sub, str(self.home), check=False)
            self.assertEqual(result.returncode, 2)
        self.assertEqual(snapshot(self.home), before)


if __name__ == "__main__":
    unittest.main()
