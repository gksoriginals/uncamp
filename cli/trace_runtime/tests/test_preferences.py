"""preferences.json migrate + durable Trace-state protection."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.memory import current_items
from trace_runtime.preferences import load_preferences, preferences_path, write_mode
from trace_runtime.preferences import read_mode
from trace_runtime.trash import fingerprint, is_trace_state
from trace_runtime.preferences import suppress
from trace_runtime.trash import TrashError, move_to_trash


class PreferencesTests(unittest.TestCase):
    def test_migrate_legacy_mode_and_suppress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root / ".trace"
            trace.mkdir()
            (trace / "project-mode.json").write_text(
                json.dumps({"mode": "full", "updated_at": "2026-01-01T00:00:00Z"}) + "\n",
                encoding="utf-8",
            )
            (trace / "suppressed-items.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "items": [{"location": "/workspace/builds", "name": "Build outputs"}],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            prefs = load_preferences(root, migrate=True)
            self.assertEqual(prefs["mode"], "default")
            self.assertEqual(prefs["suppressed_items"][0]["location"], "/workspace/builds")
            self.assertTrue(preferences_path(root).is_file())
            self.assertEqual(read_mode(root), "default")

    def test_trace_state_never_trash_or_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_mode(root, "default")
            (root / ".trace" / "memory").mkdir(parents=True)
            target = root / ".trace" / "preferences.json"
            self.assertTrue(is_trace_state(target))
            with self.assertRaises(TrashError) as ctx:
                move_to_trash(
                    root,
                    ".trace/preferences.json",
                    consent=[".trace/preferences.json"],
                    expected_fingerprint=fingerprint(target),
                )
            self.assertIn("trace-state", str(ctx.exception))
            events = [
                {
                    "event_id": "mode-persist",
                    "event_type": "setup_change",
                    "status": "active",
                    "action": "Keep",
                    "created": {"at": "2026-11-19T00:00:00Z"},
                    "what": {
                        "id": "mode",
                        "name": "default|record_only mode persistence",
                        "kind": "apps",
                        "location": str(target.resolve()),
                    },
                },
                {
                    "schema_version": 2,
                    "event_id": "build-1",
                    "event_type": "item_instruction",
                    "status": "active",
                    "recommendations": [{"situation": "After build", "recommendation": "Review exact output.",
                        "scope": "Exact project build output.", "conditions": [], "rechecks": [],
                        "evidence": "Current project build output.", "sources": ["build config"]}],
                    "created": {"at": "2026-11-19T00:00:01Z"},
                    "what": {
                        "id": "build",
                        "name": "build",
                        "kind": "builds",
                        "location": str((root / "build").resolve()),
                    },
                },
            ]
            (root / "build").mkdir()
            rows = current_items(events, project_root=root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["name"], "build")

    def test_trace_tmp_child_can_trash_with_exact_consent_and_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_mode(root, "default")
            target = root / ".trace" / "tmp" / "fixture.txt"
            target.parent.mkdir(parents=True)
            target.write_text("temporary fixture\n", encoding="utf-8")
            fp = fingerprint(target)

            destination = move_to_trash(
                root,
                ".trace/tmp/fixture.txt",
                consent=[".trace/tmp/fixture.txt"],
                expected_fingerprint=fp,
            )

            self.assertFalse(target.exists())
            self.assertEqual(destination.read_text(encoding="utf-8"), "temporary fixture\n")

            protected = root / ".trace" / "tmp" / "keep.txt"
            protected.write_text("never touch\n", encoding="utf-8")
            with self.assertRaises(TrashError) as ctx:
                move_to_trash(
                    root,
                    ".trace/tmp/keep.txt",
                    consent=[".trace/tmp/keep.txt"],
                    expected_fingerprint=fingerprint(protected),
                    never_touch=[str(protected)],
                )
            self.assertIn("never-delete", str(ctx.exception))
            self.assertTrue(protected.exists())

    def test_trace_tmp_root_and_symlink_to_durable_state_stay_protected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_mode(root, "default")
            trace_tmp = root / ".trace" / "tmp"
            trace_tmp.mkdir(parents=True)
            durable = root / ".trace" / "preferences.json"
            durable.write_text("{}\n", encoding="utf-8")
            (trace_tmp / "prefs-link").symlink_to(durable)

            for relative in (".trace/tmp", ".trace/tmp/prefs-link"):
                target = root / relative
                with self.subTest(relative=relative), self.assertRaises(TrashError):
                    move_to_trash(
                        root,
                        relative,
                        consent=[relative],
                        expected_fingerprint=fingerprint(target),
                    )

    def test_suppress_writes_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppress(root, location="/workspace/skills", name="Skills")
            data = json.loads(preferences_path(root).read_text(encoding="utf-8"))
            self.assertEqual(data["mode"], "default")
            self.assertEqual(data["suppressed_items"][0]["location"], "/workspace/skills")


if __name__ == "__main__":
    unittest.main()
