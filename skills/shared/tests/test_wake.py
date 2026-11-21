"""Host-agnostic wake assessment and find-signal baseline gating."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.find_signals import evaluate_find_signals
from shared.preferences import write_preferences
from shared.wake import assess_project_wake, format_wake_hook_output


class WakeTests(unittest.TestCase):
    def test_missing_snapshot_writes_baseline_without_wake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            first = evaluate_find_signals(root, write_baseline=True, refresh=False)
            self.assertFalse(first["changed"])
            self.assertTrue(first["baseline_written"])
            self.assertTrue(Path(first["path"]).is_file())
            second = evaluate_find_signals(root, write_baseline=True, refresh=False)
            self.assertFalse(second["changed"])
            self.assertFalse(second["baseline_written"])
            assessment = assess_project_wake(root)
            self.assertFalse(assessment["wake"])
            self.assertEqual(format_wake_hook_output(assessment), {})

    def test_pending_cue_wakes_with_dual_host_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            evaluate_find_signals(root, write_baseline=True, refresh=True)
            row = {
                "schema_version": 1,
                "kind": "hook",
                "event": "Stop",
                "host": "test",
                "project": str(root),
                "enqueued_at": "2026-01-01T00:00:00+00:00",
                "meta": {},
            }
            queue = root / ".trace" / "hook-queue.jsonl"
            queue.write_text(json.dumps(row) + "\n", encoding="utf-8")
            assessment = assess_project_wake(root)
            self.assertTrue(assessment["wake"])
            self.assertGreaterEqual(assessment["pending_hooks"], 1)
            payload = format_wake_hook_output(assessment, host="claude")
            self.assertIn("additional_context", payload)
            self.assertEqual(
                payload["hookSpecificOutput"]["additionalContext"],
                payload["additional_context"],
            )
            self.assertIn("find, decide, and record", payload["additional_context"].lower())
            self.assertNotIn("run full_pass.py", payload["additional_context"].lower())


if __name__ == "__main__":
    unittest.main()
