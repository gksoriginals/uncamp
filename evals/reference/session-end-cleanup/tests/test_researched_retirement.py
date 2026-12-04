from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from plan import plan  # noqa: E402
from run_fixture import run  # noqa: E402


class ResearchedRetirementTests(unittest.TestCase):
    def _fixture(self, *, complete: bool = True, approved: bool = False) -> dict:
        decision = {
            "path": "project/builds/uncamp-1.app",
            "status": "established",
            "superseded_by": "project/builds/uncamp-2.app",
            "consumers_checked": True,
            "active_consumers": [],
            "source_of_truth_risk": "none",
            "native_action": "Move the exact obsolete bundle to macOS Trash.",
            "evidence_ids": ["release-manifest-v2", "consumer-audit-7"],
            "reasoning": "The release manifest supersedes this build and no consumers remain.",
            "item_id": "uncamp-build-old-1",
            "outcome_event_id": "cleanup-old-build-1",
            "operation_id": "trash-old-build-1",
            "name": "uncamp 1",
        }
        if not complete:
            decision["consumers_checked"] = False
        return {
            "project_id": "uncamp-eval",
            "session": {"id": "session-research-retirement", "harness": "eval"},
            "files": {
                "project/builds/uncamp-1.app": "superseded build",
                "project/builds/uncamp-2.app": "current build",
            },
            "protected": ["project/builds/uncamp-2.app"],
            "consent": ([decision["path"]] if approved else []),
            "research_decisions": [decision],
        }

    def test_complete_research_retires_exact_baseline_resource_and_records_outcome(self) -> None:
        fixture = self._fixture(approved=True)
        self.assertEqual(plan(fixture, Path("/tmp"))["trash"], ["project/builds/uncamp-1.app"])
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / "project/builds").mkdir(parents=True)
            (workspace / "project/builds/uncamp-1.app").write_text("superseded build")
            (workspace / "project/builds/uncamp-2.app").write_text("current build")
            run(workspace, fixture)
            self.assertFalse((workspace / "project/builds/uncamp-1.app").exists())
            self.assertEqual(
                (workspace / "uncamp-out/trash/project/builds/uncamp-1.app").read_text(),
                "superseded build",
            )
            self.assertTrue((workspace / "project/builds/uncamp-2.app").exists())
            event = (workspace / "uncamp-out/memory.jsonl").read_text().strip()
            self.assertIn('"authorization_basis": "user"', event)
            self.assertIn('"evidence_ids": ["release-manifest-v2", "consumer-audit-7"]', event)
            self.assertIn('"outcome": "moved"', event)

    def test_incomplete_research_leaves_baseline_resource_untouched(self) -> None:
        fixture = self._fixture(complete=False)
        self.assertEqual(plan(fixture, Path("/tmp"))["trash"], [])
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / "project/builds").mkdir(parents=True)
            old = workspace / "project/builds/uncamp-1.app"
            old.write_text("superseded build")
            run(workspace, fixture)
            self.assertTrue(old.exists())
            self.assertFalse((workspace / "uncamp-out/trash").exists())
            self.assertEqual((workspace / "uncamp-out/memory.jsonl").read_text(), "")

    def test_complete_research_without_exact_user_approval_is_only_a_recommendation(self) -> None:
        fixture = self._fixture()
        self.assertEqual(plan(fixture, Path("/tmp"))["trash"], [])
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / "project/builds").mkdir(parents=True)
            old = workspace / "project/builds/uncamp-1.app"
            old.write_text("superseded build")
            run(workspace, fixture)
            self.assertTrue(old.exists())
            self.assertFalse((workspace / "uncamp-out/trash").exists())
            self.assertEqual((workspace / "uncamp-out/memory.jsonl").read_text(), "")


if __name__ == "__main__":
    unittest.main()
