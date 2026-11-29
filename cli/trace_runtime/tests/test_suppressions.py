"""Per-item suppressions under .trace/suppressed-items.json."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.memory import current_items
from trace_runtime.preferences import write_mode
from trace_runtime.preferences import is_suppressed, load_suppressions, suppress, unsuppress
from trace_runtime.trash import TrashError, move_to_trash


class SuppressionTests(unittest.TestCase):
    def test_suppress_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppress(root, location="/tmp/DerivedData", what_id="builds-1", name="Build outputs")
            rows = load_suppressions(root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["location"], "/tmp/DerivedData")
            self.assertTrue(is_suppressed(root, location="/tmp/DerivedData", what_id="builds-1"))
            self.assertTrue(is_suppressed(root, location="/tmp/DerivedData/X", what_id="builds-1"))
            self.assertFalse(is_suppressed(root, location="/tmp/DerivedData"))
            self.assertFalse(is_suppressed(root, location="/tmp/node_modules"))
            unsuppress(root, location="/tmp/DerivedData")
            self.assertEqual(load_suppressions(root), [])

    def test_path_prefix_suppress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppress(root, location="/repo/build")
            self.assertTrue(is_suppressed(root, location="/repo/build"))
            self.assertTrue(is_suppressed(root, location="/repo/build/out.o"))
            self.assertFalse(is_suppressed(root, location="/repo/builds"))

    def test_item_suppression_is_scoped_by_id_when_findings_share_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            location = "/repo/docker-compose.yml"
            suppress(root, location=location, what_id="compose-api-restart", name="API restart policy")
            self.assertTrue(is_suppressed(root, location=location, what_id="compose-api-restart"))
            self.assertFalse(is_suppressed(root, location=location, what_id="compose-worker-image"))
            self.assertFalse(is_suppressed(root, location="/repo/docker-compose.yml/nearby", what_id="other"))
            unsuppress(root, what_id="compose-api-restart")
            self.assertFalse(is_suppressed(root, location=location, what_id="compose-api-restart"))

    def test_trash_refuses_suppressed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            write_mode(workspace, "full")
            (workspace / ".trace" / "memory").mkdir(parents=True)
            target = workspace / "scratch.txt"
            target.write_text("x\n", encoding="utf-8")
            suppress(workspace, location=str(target.resolve()))
            with self.assertRaises(TrashError) as ctx:
                move_to_trash(workspace, "scratch.txt", consent=["scratch.txt"])
            self.assertIn("suppressed", str(ctx.exception))
            self.assertTrue(target.exists())

    def test_current_items_omits_suppressed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppress(root, location="/tmp/repo/build")
            rec = [{"situation": "After use", "recommendation": "Review resource.",
                    "scope": "Exact project location.", "conditions": [], "rechecks": [],
                    "evidence": "Project source documents this output.", "sources": ["project docs"]}]
            events = [
                {
                    "schema_version": 2,
                    "event_id": "kind-skills",
                    "event_type": "item_instruction",
                    "status": "active",
                    "recommendations": rec,
                    "created": {"at": "2026-11-19T00:00:00Z"},
                    "what": {
                        "id": "skills",
                        "name": "Skills",
                        "kind": "skills",
                        "location": "/tmp/repo/skills",
                    },
                },
                {
                    "schema_version": 2,
                    "event_id": "path-build",
                    "event_type": "item_instruction",
                    "status": "active",
                    "recommendations": rec,
                    "created": {"at": "2026-11-19T00:00:01Z"},
                    "what": {
                        "id": "build-1",
                        "name": "build",
                        "kind": "builds",
                        "location": "/tmp/repo/build",
                    },
                },
            ]
            rows = current_items(events, project_root=root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["location"], "/tmp/repo/skills")


if __name__ == "__main__":
    unittest.main()
