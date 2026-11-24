"""Kind registry. Kind is recorded, not inferred from path text (ADR-0072)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.resource_kinds import (
    ensure_seed,
    kind_location,
    load_categories,
    recorded_kind,
    suggest_kind,
    upsert_category,
)


class CategoryTests(unittest.TestCase):
    def test_seed_and_upsert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = ensure_seed(root)
            ids = {r["id"] for r in rows}
            self.assertIn("builds", ids)
            self.assertIn("skills", ids)
            upsert_category(root, kind_id="plugins", title="Plugins", symbol="puzzlepiece")
            again = load_categories(root)
            self.assertTrue(any(r["id"] == "plugins" for r in again))

    def test_kind_is_recorded_not_inferred_from_path_text(self) -> None:
        # ADR-0072: these paths used to be labeled by regex. They must not be.
        self.assertEqual(suggest_kind(path="/repo/.claude/worktrees/x"), "other")
        self.assertEqual(suggest_kind(name="Trace skills in Cursor"), "other")
        self.assertEqual(suggest_kind(path="/repo/app/build/DerivedData"), "other")
        self.assertEqual(suggest_kind(path="/tmp/unknown-blob"), "other")
        self.assertEqual(recorded_kind("builds"), "builds")
        self.assertEqual(suggest_kind(path="/repo/app/build/DerivedData", kind="builds"), "builds")
        self.assertEqual(recorded_kind("  "), "other")
        self.assertEqual(kind_location("builds"), "category:builds")


if __name__ == "__main__":
    unittest.main()
