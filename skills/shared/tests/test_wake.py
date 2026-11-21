"""Host-agnostic wake assessment and find-signal baseline gating."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.find_signals import collect_find_signals, evaluate_find_signals
from shared.preferences import write_preferences
from shared.wake import assess_project_wake, format_wake_hook_output


class WakeTests(unittest.TestCase):
    def test_missing_snapshot_writes_cheap_baseline_without_wake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            first = evaluate_find_signals(
                root, write_baseline=True, refresh=False, profile="cheap"
            )
            self.assertFalse(first["changed"])
            self.assertTrue(first["baseline_written"])
            self.assertEqual(first["profile"], "cheap")
            self.assertTrue(Path(first["path"]).is_file())
            snap = json.loads(Path(first["path"]).read_text(encoding="utf-8"))
            self.assertEqual(snap.get("profile"), "cheap")
            self.assertEqual(snap.get("top_sizes"), [])
            # Empty project still wakes for first-run inventory.
            assessment = assess_project_wake(root)
            self.assertTrue(assessment["wake"])
            self.assertTrue(assessment["needs_inventory"])
            self.assertTrue(any("inventory" in r for r in assessment["reasons"]))

    def test_cheap_profile_skips_sizing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            (root / "big").mkdir()
            (root / "big" / "blob.bin").write_bytes(b"\0" * 1024)
            cheap = collect_find_signals(root, profile="cheap")
            self.assertEqual(cheap["profile"], "cheap")
            self.assertEqual(cheap["top_sizes"], [])
            self.assertIsNone(cheap["docker_system_df"])
            full = collect_find_signals(root, profile="full")
            self.assertEqual(full["profile"], "full")
            self.assertTrue(any(row.get("path") == "big" for row in full["top_sizes"]))

    def test_pending_cue_message_is_specific_and_dual_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            # Seed one item so inventory is not the wake reason.
            mem = root / ".trace" / "memory"
            mem.mkdir(parents=True)
            from shared.memory import write_events_markdown

            write_events_markdown(
                mem,
                [
                    {
                        "schema_version": 1,
                        "event_id": "e1",
                        "event_type": "item_instruction",
                        "status": "active",
                        "what": {
                            "id": "dist",
                            "kind": "builds",
                            "location": str(root / "dist"),
                            "name": "dist",
                        },
                        "action": "Ask before Trash.",
                        "why": "seed",
                        "claim": "observed",
                        "agent": {"harness": "test", "session_id": "s"},
                        "project": {"id": "p", "consumers": []},
                        "created": {"at": "2026-01-01T00:00:00Z", "source": "observed"},
                        "can_go_when": "ask",
                        "evidence_ids": ["seed"],
                        "correction_of": None,
                    }
                ],
            )
            evaluate_find_signals(root, write_baseline=True, refresh=True, profile="cheap")
            row = {
                "schema_version": 1,
                "kind": "hook",
                "event": "Stop",
                "host": "test",
                "project": str(root),
                "enqueued_at": "2026-01-01T00:00:00+00:00",
                "meta": {},
            }
            (root / ".trace" / "hook-queue.jsonl").write_text(
                json.dumps(row) + "\n", encoding="utf-8"
            )
            assessment = assess_project_wake(root)
            self.assertTrue(assessment["wake"])
            self.assertFalse(assessment["needs_inventory"])
            self.assertGreaterEqual(assessment["pending_hooks"], 1)
            message = assessment["message"].lower()
            self.assertIn("pending hook cue", message)
            self.assertIn("about a second", message)
            self.assertIn("full_pass.py", message)
            self.assertIn("not a full disk scan", message)
            payload = format_wake_hook_output(assessment, host="claude")
            self.assertEqual(
                payload["hookSpecificOutput"]["additionalContext"],
                payload["additional_context"],
            )


if __name__ == "__main__":
    unittest.main()
