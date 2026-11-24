from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.hook_queue import enqueue_setup_review, list_pending_for_project
from trace_runtime.preferences import write_preferences


class SetupChangeCueTests(unittest.TestCase):
    def test_cue_contains_path_only_and_is_deduplicated_by_path_and_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            write_preferences(root, mode="default", configured=True)
            secret_file = root / "Dockerfile"
            secret_file.write_text("TOKEN=must-not-be-copied\n", encoding="utf-8")
            fake_home = Path(tmp) / "home"
            enqueue_setup_review(root, changed_path="Dockerfile", host="test", session_id="s1", home=fake_home)
            enqueue_setup_review(root, changed_path="Dockerfile", host="test", session_id="s1", home=fake_home)
            enqueue_setup_review(root, changed_path="compose.yaml", host="test", session_id="s1", home=fake_home)
            rows = list_pending_for_project(root, home=fake_home)
            self.assertEqual({row["meta"]["changed_path"] for row in rows}, {"Dockerfile", "compose.yaml"})
            self.assertTrue(all("must-not-be-copied" not in json.dumps(row) for row in rows))
            self.assertTrue(all(row["event"] == "setup-file-change" for row in rows))
            self.assertEqual(secret_file.read_text(encoding="utf-8"), "TOKEN=must-not-be-copied\n")

    def test_rejects_absolute_parent_and_trace_state_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            write_preferences(root, mode="default", configured=True)
            for path in ("/etc/hosts", "../outside", ".trace/memory", "nested/.trace/memory"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    enqueue_setup_review(root, changed_path=path, home=Path(tmp) / "home")

    def test_cli_refuses_unconfigured_and_symlink_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            (root / ".trace").mkdir()
            script = ROOT / "trace_runtime" / "scripts" / "setup_change_cue.py"
            env = dict(os.environ, PYTHONPATH=str(ROOT), TRACE_HOME=str(Path(tmp) / "home"))
            result = subprocess.run([sys.executable, str(script), "--project-root", str(root), "--path", "Dockerfile"], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 2)
            write_preferences(root, mode="default", configured=True)
            outside = Path(tmp) / "outside"
            outside.mkdir()
            (root / "link").symlink_to(outside, target_is_directory=True)
            result = subprocess.run([sys.executable, str(script), "--project-root", str(root), "--path", "link/setup.yml"], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 2)
            self.assertIn("resolves outside", result.stdout)


if __name__ == "__main__":
    unittest.main()
