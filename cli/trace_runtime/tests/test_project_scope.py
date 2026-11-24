"""Skills act only on Trace-configured projects."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.project_root import upsert_project
from trace_runtime.preferences import write_preferences
from trace_runtime.project_root import skills_may_act


class ProjectScopeTests(unittest.TestCase):
    def test_unconfigured_tree_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "unconfigured-repo"
            root.mkdir()
            self.assertFalse(skills_may_act(root, index_path=Path(tmp) / "index.md"))

    def test_preferences_allow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            root.mkdir()
            write_preferences(root, mode="record_only", configured=True)
            self.assertTrue(skills_may_act(root, index_path=Path(tmp) / "missing-index.md"))

    def test_index_allow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            root.mkdir()
            index = Path(tmp) / "index.md"
            mem = root / ".trace" / "memory"
            mem.mkdir(parents=True)
            upsert_project(index, project_id="p", memory_dir=mem, roots=[str(root)])
            self.assertTrue(skills_may_act(root, index_path=index))

    def test_opt_out_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            (root / ".trace").mkdir(parents=True)
            (root / ".trace" / "opt-out").write_text("", encoding="utf-8")
            write_preferences(root, mode="default", configured=True)
            self.assertFalse(skills_may_act(root, index_path=Path(tmp) / "index.md"))


if __name__ == "__main__":
    unittest.main()
