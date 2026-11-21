"""The stop hook must not hold the harness open or start cleanup work."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "hooks" / "enqueue.py"


class HookTests(unittest.TestCase):
    def invoke(self, project, payload=b'{}'):
        env = dict(os.environ, TRACE_HOME=str(project / "home"), TRACE_PROJECT=str(project))
        started = time.perf_counter()
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "--event", "stop"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        try:
            proc.stdin.write(payload)
            proc.stdin.flush()  # Deliberately do not close stdin.
            proc.wait(timeout=1)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout.read(), b'')  # No instruction to continue a turn.
            return time.perf_counter() - started
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdin.close()
            proc.stdout.close()
            proc.stderr.close()

    def test_open_stdin_does_not_hold_stop_hook(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            elapsed = self.invoke(project, b'{"session_id":"s","reason":"private prompt"}')
            record = json.loads((project / "home/hook-queue.jsonl").read_text())
            self.assertEqual(record["meta"], {"session_id": "s"})
            self.assertLess(elapsed, 1)

    def test_opt_out_and_unwritable_queue_do_not_hinder_harness(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            (project / ".trace/opt-out").write_text("opt-out")
            self.invoke(project)
            self.assertFalse((project / "home").exists())
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            (project / "home").write_text("not a directory")
            self.invoke(project)
            self.assertTrue((project / ".trace/hook-queue.jsonl").exists())

    def test_unmanaged_folder_does_not_get_trace_state(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.invoke(project)
            self.assertFalse((project / ".trace").exists())
            self.assertFalse((project / "home").exists())

    def test_plugin_copies_match_the_canonical_hook(self):
        repo = SCRIPT.parents[2]
        for host in ("cursor", "codex", "claude"):
            self.assertEqual((repo / "plugins" / host / "hooks/enqueue.py").read_bytes(), SCRIPT.read_bytes())
        market = repo / "plugins" / "marketplaces" / "trace" / "hooks" / "enqueue.py"
        self.assertEqual(market.read_bytes(), SCRIPT.read_bytes())

    def test_install_project_agent_filtering(self):
        installer = SCRIPT.parents[1] / "install_project.py"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            # Only install for cursor
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--agents", "cursor"], check=True)
            self.assertTrue((project / ".cursor" / "rules" / "trace.mdc").exists())
            self.assertTrue((project / ".cursor" / "hooks.json").exists())
            self.assertFalse((project / "AGENTS.md").exists())
            self.assertFalse((project / "CLAUDE.md").exists())

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            # Install for multiple agents: claude and codex
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--agents", "claude,codex"], check=True)
            self.assertTrue((project / "CLAUDE.md").exists())
            self.assertTrue((project / "AGENTS.md").exists())
            self.assertFalse((project / ".cursor" / "rules" / "trace.mdc").exists())

    def test_install_project_local_mode_skips_tracked_rules(self):
        installer = SCRIPT.parents[1] / "install_project.py"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".git" / "info").mkdir(parents=True)
            (project / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
            (project / "AGENTS.md").write_text("# Existing\n", encoding="utf-8")
            (project / "CLAUDE.md").write_text("# Existing Claude\n", encoding="utf-8")
            subprocess.run(
                [
                    sys.executable,
                    str(installer),
                    "--project",
                    str(project),
                    "--agents",
                    "claude,codex,cursor",
                    "--mode",
                    "local",
                ],
                check=True,
            )
            self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), "# Existing\n")
            self.assertEqual((project / "CLAUDE.md").read_text(encoding="utf-8"), "# Existing Claude\n")
            self.assertFalse((project / ".cursor" / "rules" / "trace.mdc").exists())
            self.assertTrue((project / ".claude" / "settings.local.json").exists())
            self.assertTrue((project / ".cursor" / "hooks.json").exists())
            self.assertTrue((project / ".codex" / "hooks.json").exists())
            exclude = (project / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn(".trace/", exclude)
            prefs = json.loads((project / ".trace" / "preferences.json").read_text(encoding="utf-8"))
            self.assertEqual(prefs["mode"], "discovery")
