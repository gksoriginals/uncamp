#!/usr/bin/env python3
"""full_pass.py reviews setup cues and lists items without enacting."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "trace_runtime" / "scripts" / "full_pass.py"
sys.path.insert(0, str(ROOT))

from trace_runtime.preferences import write_preferences  # noqa: E402


class FullPassTests(unittest.TestCase):
    def test_full_pass_exposes_agent_observed_setup_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            row = {"schema_version": 1, "kind": "setup-cue", "event": "setup-file-change",
                   "host": "test", "project": str(proj), "enqueued_at": "2026-01-01T00:00:00Z",
                   "meta": {"changed_path": "compose.yaml", "session_id": "s1"}}
            (proj / ".trace/pending-cues.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            env = dict(os.environ, TRACE_HOME=str(home), PYTHONPATH=str(ROOT))
            completed = subprocess.run([sys.executable, str(SCRIPT), "--json", "--project-root", str(proj)],
                                       capture_output=True, text=True, check=False, env=env, cwd=str(ROOT))
            self.assertEqual(completed.returncode, 0, completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertEqual(payload["setup_review_paths"], ["compose.yaml"])
            self.assertIn("compose.yaml", payload["next"])

    def test_full_pass_drains_and_lists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            row = {
                "schema_version": 1,
                "kind": "setup-cue",
                "event": "setup-file-change",
                "host": "test",
                "project": str(proj),
                "enqueued_at": "2026-01-01T00:00:00Z",
                "meta": {},
            }
            (proj / ".trace/pending-cues.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            env = dict(os.environ)
            env["TRACE_HOME"] = str(home)
            env["PYTHONPATH"] = str(ROOT)
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--json", "--project-root", str(proj)],
                capture_output=True,
                text=True,
                check=False,
                env=env,
                cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "default")
            self.assertEqual(len(payload["setup_cues"]), 1)
            self.assertIn('"status": "handled"', (proj / ".trace/pending-cues.jsonl").read_text())
            self.assertIn("not permission", payload["next"].lower())
            self.assertIn("explicit yes for the exact change", payload["next"].lower())
            self.assertIn("recheck exact identity", payload["next"].lower())
            self.assertFalse((proj / ".trace" / "find-signals.json").exists())
            self.assertNotIn("inventory_work", payload)

    def test_full_pass_refuses_unconfigured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--json", "--project-root", str(proj)],
                capture_output=True,
                text=True,
                check=False,
                env=env,
                cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            payload = json.loads(completed.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn("skills_may_act", payload["error"])


if __name__ == "__main__":
    unittest.main()
