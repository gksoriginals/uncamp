#!/usr/bin/env python3
"""Host install.sh round-trip: skills, trace_runtime, Cursor local plugin."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import fake_host_tools  # noqa: E402,F401  (fake uv/claude on PATH)

REPO = Path(__file__).resolve().parents[3]
INSTALL = REPO / "scripts" / "install-skills.sh"


def fixture_env(home: Path, *, path: str) -> dict:
    env = dict(os.environ, HOME=str(home), PATH=path, PYTHON=sys.executable)
    if sys.platform != "darwin":
        return env
    # FileManager uses the signed-in user's Trash even with temporary HOME.
    # Substitute that OS boundary with a move into this fixture's own Trash.
    tools = home / "test-tools"
    tools.mkdir()
    swift = tools / "swift"
    swift.write_text(f"#!{sys.executable}\n" + """
import os, sys, uuid
from pathlib import Path
source = Path(sys.argv[2]).resolve()
home = Path(os.environ['HOME']).resolve()
assert source.is_relative_to(home)
trash = home / 'fixture-trash' / uuid.uuid4().hex
trash.mkdir(parents=True)
destination = trash / source.name
source.rename(destination)
print(destination)
""")
    swift.chmod(0o755)
    return dict(env, PATH=f"{tools}:{path}")


class InstallShTests(unittest.TestCase):
    def test_all_scripts_shell_entrypoints_are_executable(self) -> None:
        scripts = sorted((REPO / "scripts").glob("*.sh"))
        self.assertTrue(scripts)
        for script in scripts:
            with self.subTest(script=script.name):
                self.assertTrue(script.stat().st_mode & 0o111, f"{script} must be executable")

    def test_install_uninstall_host_unit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            env = fixture_env(home, path=os.environ["PATH"])
            # First install
            r1 = subprocess.run(
                ["bash", str(INSTALL), "--host", "cursor"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            skills = home / ".cursor" / "skills"
            self.assertTrue((skills / "trace-session-end" / "SKILL.md").is_file())
            self.assertTrue((skills / "trace_runtime" / "mcp_server.py").is_file())
            self.assertFalse((skills / "trace_runtime" / "scripts" / "full_pass.py").exists())
            self.assertFalse((skills / "trace_runtime" / "scripts" / "tracectl").exists())
            plugin = home / ".cursor" / "plugins" / "local" / "trace"
            self.assertTrue((plugin / ".cursor-plugin" / "plugin.json").is_file())
            self.assertTrue((plugin / "hooks" / "enqueue.py").is_file())
            self.assertFalse((skills / "trace_runtime" / "scripts" / "trash_check.py").exists())
            self.assertTrue((skills / "trace_runtime" / "scripts" / "_runtime_path.py").is_file())
            self.assertTrue((skills / "trace_runtime" / "cli_contract.py").is_file())
            self.assertTrue((home / ".trace" / "skills_source.txt").is_file())
            # Simulate an upgrade from the previous helper-CLI package. The
            # unchanged legacy wrapper is retired to Trash during reinstall.
            stale = skills / "trace_runtime" / "scripts" / "full_pass.py"
            stale.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / "cli" / "trace_runtime" / "scripts" / "full_pass.py", stale)
            stale_cli = skills / "trace_runtime" / "scripts" / "tracectl"
            shutil.copy2(REPO / "cli" / "trace_runtime" / "scripts" / "tracectl", stale_cli)
            # Idempotent second install
            r2 = subprocess.run(
                ["bash", str(INSTALL), "--host", "cursor"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            self.assertFalse(stale.exists())
            self.assertFalse(stale_cli.exists())
            self.assertTrue((skills / "trace_runtime").is_dir())
            # Uninstall removes skills + shared + plugin + source marker
            r3 = subprocess.run(
                ["bash", str(INSTALL), "--uninstall", "--host", "cursor"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(r3.returncode, 0, r3.stderr + r3.stdout)
            self.assertFalse((skills / "trace-session-end").exists())
            self.assertFalse((skills / "trace_runtime").exists())
            self.assertFalse(plugin.exists())
            self.assertFalse((home / ".trace" / "skills_source.txt").exists())

    def test_selected_skills_pass_through_compatibility_entrypoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            env = fixture_env(home, path=os.environ["PATH"])
            result = subprocess.run(
                ["bash", str(INSTALL), "--host", "cursor", "--skills", "trace-session-end"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            skills = home / ".cursor" / "skills"
            self.assertTrue((skills / "trace-session-end" / "SKILL.md").is_file())
            self.assertFalse((skills / "trace-hygienic-setup").exists())
            self.assertFalse((skills / "trace-memory-writer").exists())

    def test_marketplace_sync_for_codex_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            # Avoid depending on real codex/claude CLIs in PATH for registration.
            uv = shutil.which("uv")
            self.assertIsNotNone(uv, "MCP host installation requires uv")
            env = fixture_env(home, path=f"{Path(uv).parent}:/usr/bin:/bin")
            r1 = subprocess.run(
                ["bash", str(INSTALL), "--host", "codex"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            market = home / ".trace-plugins" / "marketplace"
            self.assertTrue((market / "hooks" / "enqueue.py").is_file())
            self.assertTrue((market / ".codex-plugin" / "plugin.json").is_file())
            self.assertTrue((market / ".claude-plugin" / "marketplace.json").is_file())
            r2 = subprocess.run(
                ["bash", str(INSTALL), "--uninstall", "--host", "codex"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            self.assertFalse(market.exists())


if __name__ == "__main__":
    unittest.main()
