#!/usr/bin/env python3
"""full_pass.py drains hooks and lists items without enacting."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "shared" / "scripts" / "full_pass.py"
sys.path.insert(0, str(ROOT))

from shared.preferences import write_preferences  # noqa: E402


class FullPassTests(unittest.TestCase):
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
                "kind": "hook",
                "event": "stop",
                "host": "test",
                "project": str(proj),
                "enqueued_at": "2026-01-01T00:00:00Z",
                "meta": {},
            }
            (home / "hook-queue.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            env = dict(os.environ)
            env["TRACE_HOME"] = str(home)
            env["PYTHONPATH"] = str(ROOT)
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj)],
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
            self.assertEqual(len(payload["hooks_drained"]), 1)
            self.assertFalse((home / "hook-queue.jsonl").exists())
            self.assertIn("harness ask", payload["next"].lower())
            self.assertIn("consent_check", payload["next"].lower())
            self.assertTrue((proj / ".trace" / "find-signals.json").is_file())
            self.assertTrue(str(payload.get("find_signals_path") or "").endswith("find-signals.json"))

    def test_full_pass_refuses_unconfigured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj)],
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
