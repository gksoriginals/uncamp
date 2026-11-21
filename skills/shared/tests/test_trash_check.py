#!/usr/bin/env python3
"""trash_check.py shares reason codes with the app TrashService."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "shared" / "scripts" / "trash_check.py"
sys.path.insert(0, str(ROOT))

from shared.preferences import write_preferences  # noqa: E402
from shared.safety import fingerprint  # noqa: E402


class TrashCheckTests(unittest.TestCase):
    def test_record_only_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="record_only", configured=True)
            target = proj / "scratch.txt"
            target.write_text("x\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--path",
                    str(target),
                    "--project-root",
                    str(proj),
                    "--expected-fingerprint",
                    fingerprint(target),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 2)
            payload = json.loads(completed.stdout)
            self.assertEqual(payload["reason"], "record-only")

    def test_ok_in_full_for_untracked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "scratch.txt"
            target.write_text("x\n", encoding="utf-8")
            fp = fingerprint(target)
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--path",
                    str(target),
                    "--project-root",
                    str(proj),
                    "--expected-fingerprint",
                    fp,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            payload = json.loads(completed.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["fingerprint"], fp)

    def test_installed_layout_imports(self) -> None:
        """Host install renames shared → trace-shared; scripts must still import."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            skills = home / ".cursor" / "skills"
            skills.mkdir(parents=True)
            import shutil

            shutil.copytree(
                ROOT / "shared",
                skills / "trace-shared",
                ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc"),
            )
            script = skills / "trace-shared" / "scripts" / "trash_check.py"
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "a.txt"
            target.write_text("a\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--path",
                    str(target),
                    "--project-root",
                    str(proj),
                    "--expected-fingerprint",
                    fingerprint(target),
                ],
                capture_output=True,
                text=True,
                check=False,
                env=dict(os.environ),
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)


if __name__ == "__main__":
    unittest.main()
