"""record_only→default writes a pending reconcile hint; consume clears it."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.preferences import write_mode
from trace_runtime.preferences import consume_reconcile, peek_reconcile, reconcile_hint_path


class ReconcileHintTests(unittest.TestCase):
    def test_record_only_to_default_requests_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_mode(root, "record_only")
            self.assertIsNone(peek_reconcile(root))
            write_mode(root, "default")
            pending = peek_reconcile(root)
            self.assertIsNotNone(pending)
            assert pending is not None
            self.assertEqual(pending["status"], "pending")
            self.assertEqual(pending["from_mode"], "record_only")
            self.assertEqual(pending["to_mode"], "default")
            consume_reconcile(root, agent="cursor", summary="reconciled")
            self.assertIsNone(peek_reconcile(root))
            data = json.loads(reconcile_hint_path(root).read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "consumed")

    def test_already_full_does_not_reissue_after_consume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_mode(root, "default")
            consume_reconcile(root, agent="test", summary="done")
            self.assertIsNone(peek_reconcile(root))
            write_mode(root, "default")
            self.assertIsNone(peek_reconcile(root))


if __name__ == "__main__":
    unittest.main()
