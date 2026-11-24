#!/usr/bin/env python3
"""trash_path.py requires fingerprint and configured project."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "trace_runtime" / "scripts" / "trash_path.py"
sys.path.insert(0, str(ROOT))

from trace_runtime.preferences import write_preferences  # noqa: E402
from trace_runtime.trash import fingerprint  # noqa: E402


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    return env


class TrashPathCliTests(unittest.TestCase):
    def test_requires_fingerprint_flag(self) -> None:
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--relative", "x", "--consent"],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(ROOT),
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("expected-fingerprint", completed.stderr.lower())

    def test_refuses_unconfigured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            target = proj / "scratch.txt"
            target.write_text("x\n", encoding="utf-8")
            fp = fingerprint(target)
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--project-root",
                    str(proj),
                    "--relative",
                    "scratch.txt",
                    "--consent",
                    "--expected-fingerprint",
                    fp,
                    "--eval-trash",
                ],
                capture_output=True,
                text=True,
                check=False,
                env=_env(),
                cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("skills_may_act", completed.stdout)

    def test_moves_with_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="full", configured=True)
            target = proj / "scratch.txt"
            target.write_text("x\n", encoding="utf-8")
            fp = fingerprint(target)
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--project-root",
                    str(proj),
                    "--relative",
                    "scratch.txt",
                    "--consent",
                    "--expected-fingerprint",
                    fp,
                    "--eval-trash",
                ],
                capture_output=True,
                text=True,
                check=False,
                env=_env(),
                cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            payload = json.loads(completed.stdout)
            self.assertTrue(payload["ok"])
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
