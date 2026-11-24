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
SCRIPT = ROOT / "trace_runtime" / "scripts" / "trash_check.py"
sys.path.insert(0, str(ROOT))

from trace_runtime.preferences import write_preferences  # noqa: E402
from trace_runtime.trash import fingerprint  # noqa: E402


class TrashCheckTests(unittest.TestCase):
    def test_trace_tmp_child_passes_but_trace_preferences_remain_protected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            (proj / ".trace" / "tmp").mkdir(parents=True)
            write_preferences(proj, mode="default", configured=True)
            targets = [
                (proj / ".trace" / "tmp" / "fixture.txt", True),
                (proj / ".trace" / "preferences.json", False),
            ]
            for target, expected_ok in targets:
                with self.subTest(path=target):
                    if not target.exists():
                        target.write_text("temporary\n", encoding="utf-8")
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
                    payload = json.loads(completed.stdout)
                    self.assertEqual(payload["ok"], expected_ok, payload)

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
        """A host skills bundle places the private package beside its entry scripts."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            skills = home / ".cursor" / "skills"
            skills.mkdir(parents=True)
            import shutil

            from trace_runtime.install_manifest import bundle_files
            for relative, source in bundle_files(ROOT.parent, ("trace-hygienic-setup", "trace-session-end", "trace-memory-writer", "trace")):
                destination = skills / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            script = skills / "trace_runtime" / "scripts" / "trash_check.py"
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
