"""Storage signal helpers stay cheap."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.storage import collect_find_signals, lockfile_hashes
from trace_runtime.preferences import write_preferences


class StorageSignalTests(unittest.TestCase):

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
            self.assertNotIn("docker_system_df", cheap)
            full = collect_find_signals(root, profile="full")
            self.assertEqual(full["profile"], "full")
            self.assertTrue(any(row.get("path") == "big" for row in full["top_sizes"]))
            self.assertNotIn("docker_system_df", full)


if __name__ == "__main__":
    unittest.main()
