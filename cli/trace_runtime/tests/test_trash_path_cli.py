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

    def test_explicit_user_yes_moves_exact_researched_path_and_records_basis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "builds" / "old.app"
            target.parent.mkdir()
            target.write_text("superseded build\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj),
                 "--relative", "builds/old.app", "--consent", "--expected-fingerprint", fingerprint(target),
                 "--research-evidence-id", "release-manifest-v2",
                 "--research-evidence-id", "consumer-audit-7",
                 "--decision-reasoning", "Superseded by the current release; consumers were checked.",
                 "--eval-trash"],
                capture_output=True, text=True, check=False, env=_env(), cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            payload = json.loads(completed.stdout)
            self.assertEqual(payload["authorization_basis"], "user")
            self.assertFalse(target.exists())
            ledger = json.loads((proj / ".trace" / "trash-ledger.jsonl").read_text().splitlines()[0])
            self.assertEqual(ledger["evidence_ids"], ["release-manifest-v2", "consumer-audit-7"])
            self.assertIn("Superseded", ledger["decision_reasoning"])

    def test_research_decision_requires_evidence_and_reasoning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "old-build.app"
            target.write_text("old\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj),
                 "--relative", target.name, "--consent", "--expected-fingerprint", fingerprint(target),
                 "--research-evidence-id", "release-manifest-v2", "--eval-trash"],
                capture_output=True, text=True, check=False, env=_env(), cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("requires evidence ids and decision reasoning", completed.stdout)
            self.assertTrue(target.exists())

    def test_complete_research_still_requires_explicit_user_yes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "old-build.app"
            target.write_text("old\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj),
                 "--relative", target.name, "--expected-fingerprint", fingerprint(target),
                 "--research-evidence-id", "release-manifest-v2",
                 "--decision-reasoning", "The release manifest shows this build is superseded.",
                 "--eval-trash"],
                capture_output=True, text=True, check=False, env=_env(), cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("explicit user approval", completed.stdout)
            self.assertTrue(target.exists())

    def test_research_decision_rechecks_fingerprint_before_moving(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="default", configured=True)
            target = proj / "old-build.app"
            target.write_text("changed build\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj),
                 "--relative", target.name, "--consent", "--expected-fingerprint", "file:stale:0:0:stale",
                 "--research-evidence-id", "release-manifest-v2",
                 "--decision-reasoning", "The release manifest says superseded.", "--eval-trash"],
                capture_output=True, text=True, check=False, env=_env(), cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("fingerprint-mismatch", completed.stdout)
            self.assertTrue(target.exists())

    def test_record_only_rejects_researched_disk_retirement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            write_preferences(proj, mode="record_only", configured=True)
            target = proj / "old-build.app"
            target.write_text("obsolete\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--project-root", str(proj),
                 "--relative", target.name, "--consent", "--expected-fingerprint", fingerprint(target),
                 "--research-evidence-id", "release-manifest-v2",
                 "--decision-reasoning", "Superseded and no consumers remain.", "--eval-trash"],
                capture_output=True, text=True, check=False, env=_env(), cwd=str(ROOT),
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("record-only", completed.stdout)
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
