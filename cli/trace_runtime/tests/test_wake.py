"""Host-agnostic wake assessment; optional signals do not trigger inspection."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.storage import collect_find_signals, lockfile_hashes
from trace_runtime.preferences import write_preferences
from trace_runtime.wake import assess_project_wake, format_wake_hook_output, helper_command


class WakeTests(unittest.TestCase):
    def test_setup_change_cue_wakes_harness_with_path_and_no_scanner(self) -> None:
        from trace_runtime.hook_queue import enqueue_setup_review

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            write_preferences(root, mode="default", configured=True)
            home = Path(tmp) / "home"
            enqueue_setup_review(root, changed_path="compose.yaml", session_id="s1", home=home)
            with mock.patch("trace_runtime.hook_queue.Path.home", return_value=home):
                assessment = assess_project_wake(root)
            self.assertTrue(assessment["wake"])
            self.assertEqual(assessment["setup_review_paths"], ["compose.yaml"])
            self.assertIn("compose.yaml", " ".join(assessment["reasons"]))
            self.assertIn("harness chooses how", assessment["message"])
            self.assertNotIn("setup-file scan", assessment["message"].lower())

    def test_missing_items_wakes_for_harness_led_inventory_without_signal_scan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_home = Path(tmp) / "home"
            fake_home.mkdir()
            write_preferences(root, mode="default", configured=True)
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            (root / "dist").mkdir()
            (root / "dist" / "bundle.bin").write_bytes(b"\0" * 2048)
            # Isolate from the developer's real ~/.local/bin/tracectl.
            with mock.patch.dict(os.environ, {"HOME": str(fake_home)}, clear=False):
                with mock.patch("trace_runtime.wake.Path.home", return_value=fake_home):
                    with mock.patch("trace_runtime.wake.shutil.which", return_value=None):
                        assessment = assess_project_wake(root)
            self.assertTrue(assessment["wake"])
            self.assertTrue(assessment["needs_inventory"])
            self.assertNotIn("signals_changed", assessment)
            self.assertFalse((root / ".trace" / "find-signals.json").exists())
            message = assessment["message"]
            self.assertIn("Not about your current edit", message)
            self.assertIn("does not prescribe a discovery tool", message)
            self.assertIn("Independent of the current user request", message)
            self.assertNotIn("dist/ ", message)
            cmd = assessment.get("helper_command") or ""
            self.assertTrue(cmd.startswith("python3 "), msg=cmd)
            self.assertNotIn(sys.executable, cmd)
            self.assertNotIn("tracectl", cmd)
            self.assertIn("--project-root", cmd)
            self.assertIn("full_pass.py", cmd)

    def test_helper_command_uses_python3_not_sys_executable(self) -> None:
        """Must not leak the developer's real ~/.local/bin/tracectl into the assertion."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_home = Path(tmp) / "home"
            fake_home.mkdir()
            with mock.patch.dict(os.environ, {"HOME": str(fake_home)}, clear=False):
                with mock.patch("trace_runtime.wake.Path.home", return_value=fake_home):
                    with mock.patch("trace_runtime.wake.shutil.which", return_value=None):
                        cmd = helper_command(root)
            self.assertIsNotNone(cmd)
            assert cmd is not None
            self.assertTrue(cmd.startswith("python3 "), msg=cmd)
            self.assertNotIn(sys.executable, cmd)
            self.assertNotIn("tracectl", cmd)
            self.assertIn("full_pass.py", cmd)
            # Under a temp HOME with no host installs, fall back to this checkout's scripts.
            self.assertIn("/cli/trace_runtime/scripts/full_pass.py", cmd.replace("\\", "/"))

    def test_lockfile_hashes_does_not_walk_dependency_trees(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            nested = root / "node_modules" / "pkg"
            nested.mkdir(parents=True)
            (nested / "package-lock.json").write_text("{}\n", encoding="utf-8")
            for i in range(200):
                (nested / f"f{i}.js").write_text("x\n", encoding="utf-8")
            rows = lockfile_hashes(root)
            paths = {row["path"] for row in rows}
            self.assertIn("package-lock.json", paths)
            self.assertFalse(any("node_modules" in p for p in paths))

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

    def test_pending_cue_message_uses_absolute_helper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            mem = root / ".trace" / "memory"
            mem.mkdir(parents=True)
            from trace_runtime.memory import write_events_markdown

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
            message = assessment["message"]
            self.assertIn("pending hook cue", message.lower())
            self.assertIn("not finished work", message.lower())
            self.assertIn("Removals (separate)", message)
            payload = format_wake_hook_output(assessment, host="claude")
            self.assertEqual(
                payload["hookSpecificOutput"]["additionalContext"],
                payload["additional_context"],
            )


if __name__ == "__main__":
    unittest.main()
