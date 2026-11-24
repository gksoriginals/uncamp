#!/usr/bin/env python3
"""Cue-to-run coverage + Trash only-copy ledger (ADR-0057)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from trace_runtime.coverage_ledger import coverage_summary, record_cue, record_pass  # noqa: E402
from trace_runtime.trash import rescue_paths  # noqa: E402
from trace_runtime.trash import fingerprint  # noqa: E402
from trace_runtime.trash import open_only_copy_risks, record_trash_move  # noqa: E402


ENQUEUE = REPO / "plugins" / "trace" / "hooks" / "enqueue.py"
TRASH_PATH = ROOT / "trace_runtime" / "scripts" / "trash_path.py"
FULL_PASS = ROOT / "trace_runtime" / "scripts" / "full_pass.py"


class CoverageAndTrashLedgerTests(unittest.TestCase):
    def test_cue_pending_then_followed_by_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".trace").mkdir()
            record_cue(root, session_id="s1", host="cursor", event="stop")
            summary = coverage_summary(root)
            self.assertEqual(summary["pending_cues"], 1)
            record_pass(root, session_ids=["s1"], source="full_pass")
            after = coverage_summary(root)
            self.assertEqual(after["pending_cues"], 0)
            self.assertGreaterEqual(after["followed_sessions"], 1)

    def test_enqueue_writes_coverage_cue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            project = Path(tmp) / "proj"
            project.mkdir()
            (project / ".trace").mkdir()
            env = dict(os.environ, TRACE_HOME=str(home), TRACE_PROJECT=str(project))
            subprocess.run(
                [sys.executable, str(ENQUEUE), "--event", "stop", "--host", "cursor"],
                input=b'{"session_id":"live-1"}',
                env=env,
                check=True,
            )
            summary = coverage_summary(project)
            self.assertEqual(summary["pending_cues"], 1)
            self.assertEqual(summary["pending"][0]["session_id"], "live-1")

    def test_trash_only_copy_without_rescue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".trace").mkdir()
            (root / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            target = root / "scratch" / "solo.txt"
            target.parent.mkdir()
            target.write_text("unique\n", encoding="utf-8")
            fp = fingerprint(target)
            row = record_trash_move(
                root,
                source_path=str(target),
                trash_destination="/Trash/solo.txt",
                fingerprint_before=fp,
                bytes_moved=7,
            )
            self.assertTrue(row["only_copy_in_trash"])
            self.assertFalse(row["rescued_copy_kept"])
            risks = open_only_copy_risks(root)
            self.assertEqual(risks["count"], 1)

    def test_trash_path_clears_only_copy_when_rescued(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".trace").mkdir()
            (root / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            target = root / "scratch" / "solo.txt"
            target.parent.mkdir()
            target.write_text("unique\n", encoding="utf-8")
            fp = fingerprint(target)
            rescue_paths(root, [target])
            proc = subprocess.run(
                [
                    sys.executable,
                    str(TRASH_PATH),
                    "--project-root",
                    str(root),
                    "--relative",
                    "scratch/solo.txt",
                    "--consent",
                    "--expected-fingerprint",
                    fp,
                    "--eval-trash",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["only_copy_in_trash"])
            self.assertTrue(payload["rescued_copy_kept"])
            self.assertEqual(open_only_copy_risks(root)["count"], 0)

    def test_full_pass_includes_coverage_and_risks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            root = Path(tmp) / "proj"
            root.mkdir()
            (root / ".trace").mkdir()
            (root / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            record_cue(root, session_id="s-full", host="claude", event="Stop")
            queue = home / "hook-queue.jsonl"
            queue.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "hook",
                        "event": "stop",
                        "host": "claude",
                        "project": str(root),
                        "enqueued_at": "2026-01-01T00:00:00Z",
                        "meta": {"session_id": "s-full"},
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            env = dict(os.environ, TRACE_HOME=str(home))
            proc = subprocess.run(
                [sys.executable, str(FULL_PASS), "--json", "--project-root", str(root)],
                capture_output=True,
                text=True,
                check=True,
                env=env,
            )
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertIn("coverage", payload)
            self.assertIn("trash_only_copy_risks", payload)
            self.assertEqual(payload["coverage"]["pending_cues"], 0)


if __name__ == "__main__":
    unittest.main()
