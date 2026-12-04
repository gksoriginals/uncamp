"""Registering and unregistering projects from several processes at once must not drop other rows."""
from __future__ import annotations

import multiprocessing
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trace_runtime import setup  # noqa: E402
from trace_runtime.project_root import load_index  # noqa: E402


def _churn(home: str, index: str, name: str) -> None:
    root = Path(home) / "projects" / name
    root.mkdir(parents=True, exist_ok=True)
    for _ in range(6):
        setup._register_project(Path(home), root, "local", index_path=Path(index))
        setup._unregister_project(Path(home), root, index_path=Path(index))


class IndexConcurrencyTests(unittest.TestCase):
    def test_parallel_register_and_unregister_keep_other_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            index = home / ".trace" / "projects.md"
            stable = home / "projects" / "stable"
            stable.mkdir(parents=True)
            setup._register_project(home, stable, "local", index_path=index)
            ctx = multiprocessing.get_context("spawn")
            procs = [ctx.Process(target=_churn, args=(str(home), str(index), f"p{i}")) for i in range(6)]
            for proc in procs:
                proc.start()
            for proc in procs:
                proc.join(120)
                self.assertEqual(proc.exitcode, 0)
            roots = [root for row in load_index(index).get("projects", []) for root in row.get("roots", [])]
            self.assertEqual(roots, [str(stable.resolve())])


if __name__ == "__main__":
    unittest.main()
