"""Find signals, rescue, consent, space accounting, deep dir fingerprints."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.approvals import exact_item_approved, require_exact_or_ask  # noqa: E402
from trace_runtime.trash import _DIR_FP_MAX_ENTRIES, fingerprint  # noqa: E402
from trace_runtime.core import SchemaError, validate_memory_event  # noqa: E402


def _base_event(**overrides):
    event = {
        "schema_version": 1,
        "event_id": "e1",
        "event_type": "cleanup_outcome",
        "what": {"id": "a", "kind": "build", "location": "/tmp/x", "bytes": 10, "completeness": "known"},
        "why": "Moved approved output to Trash",
        "claim": "observed",
        "action": "Removed",
        "agent": {"harness": "codex", "session_id": "s"},
        "project": {"id": "p"},
        "created": {"at": "2026-01-01T00:00:00Z", "source": "observed"},
        "can_go_when": "After consent",
        "evidence_ids": ["ev1"],
        "correction_of": None,
        "cleanup": {
            "outcome": "moved",
            "operation_id": "op1",
            "trash_destination": "/Trash/x",
        },
    }
    event.update(overrides)
    return event


class OpenGapTests(unittest.TestCase):
    def test_deep_dir_fingerprint_changes_on_nested_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dir"
            nested = root / "a" / "b"
            nested.mkdir(parents=True)
            target = nested / "file.txt"
            target.write_text("one\n", encoding="utf-8")
            before = fingerprint(root)
            target.write_text("two\n", encoding="utf-8")
            after = fingerprint(root)
            self.assertNotEqual(before, after)
            self.assertTrue(before.startswith("dir:"))
            self.assertEqual(before.count(":"), 4)

    def test_deep_dir_fingerprint_totals_catch_edits_past_sample(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dir"
            root.mkdir()
            # Create more than the sample cap so the last file is not digested by path/size/mtime alone.
            for i in range(_DIR_FP_MAX_ENTRIES + 3):
                (root / f"f{i:05d}.txt").write_text("x\n", encoding="utf-8")
            before = fingerprint(root)
            late = root / f"f{_DIR_FP_MAX_ENTRIES + 2:05d}.txt"
            late.write_text("changed past sample\n", encoding="utf-8")
            after = fingerprint(root)
            self.assertNotEqual(before, after)

    def test_standing_consent_requires_exact_path_and_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "build" / "out"
            path.mkdir(parents=True)
            (path / "x").write_text("x", encoding="utf-8")
            fp = fingerprint(path)
            self.assertTrue(
                exact_item_approved(
                    path,
                    expected_fingerprint=fp,
                    approvals=[{"path": str(path), "fingerprint": fp}],
                )
            )
            self.assertFalse(
                exact_item_approved(
                    path,
                    expected_fingerprint=fp,
                    approvals=[{"path": str(path), "fingerprint": "stale"}],
                )
            )
            other = Path(tmp) / "build" / "other"
            other.mkdir()
            self.assertFalse(
                exact_item_approved(
                    other,
                    expected_fingerprint=fingerprint(other),
                    approvals=[{"path": str(path), "fingerprint": fp}],
                )
            )
            decision = require_exact_or_ask(path, approvals=[])
            self.assertFalse(decision["may_skip_ask"])




if __name__ == "__main__":
    unittest.main()
