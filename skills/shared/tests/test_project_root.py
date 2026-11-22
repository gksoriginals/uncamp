"""Primary worktree resolves to Trace project root."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.preferences import find_project_root
from shared.project_root import is_project_trace_dir, primary_worktree_path, trace_project_root
from shared.hook_queue import drain_hooks
from shared.hook_queue import write_both, load_queue_markdown


def _git(cwd: Path, args: list[str], env: dict) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=env, text=True)


class ProjectRootTests(unittest.TestCase):
    def test_ignores_global_home_trace_and_bare_ancestor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            (home / ".trace").mkdir()
            (home / ".trace" / "index.md").write_text("# index\n", encoding="utf-8")
            projects = home / "projects"
            projects.mkdir()
            (projects / ".trace").mkdir()  # stray bare folder, no project markers
            leaf = projects / "Client" / "app-be"
            leaf.mkdir(parents=True)
            # Patch home for is_project_trace_dir global check via env is hard; call with
            # leaf that only has bare ancestors — should return leaf, not projects/.
            root = trace_project_root(leaf)
            self.assertEqual(root, leaf.resolve())
            self.assertFalse(is_project_trace_dir(projects))
            self.assertIsNone(find_project_root(leaf))

    def test_find_project_root_matches_is_project_trace_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            leaf = Path(tmp) / "repo" / "nested"
            leaf.mkdir(parents=True)
            root = Path(tmp) / "repo"
            (root / ".trace").mkdir()
            (root / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"record_only","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            self.assertTrue(is_project_trace_dir(root))
            self.assertEqual(find_project_root(leaf), root.resolve())
            self.assertEqual(trace_project_root(leaf), root.resolve())

    def test_linked_worktree_maps_to_primary(self) -> None:
        env = dict(os.environ)
        env.update(
            {
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            primary = Path(tmp) / "primary"
            primary.mkdir()
            _git(primary, ["init", "-b", "main"], env)
            (primary / "README.md").write_text("x\n", encoding="utf-8")
            _git(primary, ["add", "README.md"], env)
            _git(primary, ["commit", "-m", "i"], env)
            (primary / ".trace").mkdir()
            (primary / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"record_only","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            wt = Path(tmp) / "wt"
            _git(primary, ["worktree", "add", str(wt), "HEAD"], env)
            self.assertEqual(trace_project_root(wt), primary.resolve())
            self.assertEqual(primary_worktree_path(wt), primary.resolve())

    def test_drain_hooks_filters_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            proj = Path(tmp) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            other = Path(tmp) / "other"
            other.mkdir()
            lines = [
                {
                    "schema_version": 1,
                    "kind": "hook",
                    "event": "stop",
                    "host": "test",
                    "project": str(proj),
                    "enqueued_at": "2026-01-01T00:00:00Z",
                    "meta": {},
                },
                {
                    "schema_version": 1,
                    "kind": "hook",
                    "event": "stop",
                    "host": "test",
                    "project": str(other),
                    "enqueued_at": "2026-01-01T00:00:01Z",
                    "meta": {},
                },
            ]
            import json

            (home / "hook-queue.jsonl").write_text(
                "\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8"
            )
            rows = drain_hooks(proj, home=home)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["project"], str(proj))
            # Other projects' rows must be rewritten to the shared home queue.
            remaining = (home / "hook-queue.jsonl").read_text(encoding="utf-8")
            self.assertIn(str(other), remaining)
            self.assertNotIn(str(proj), remaining)

    def test_queue_md_round_trip_null_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".trace").mkdir()
            item = {
                "schema_version": 1,
                "id": "dl1",
                "project_id": "p",
                "agent": "a",
                "session_id": "s",
                "artifact_id": "x",
                "action": "review",
                "why_doubtful": "unsure",
                "bytes": None,
                "completeness": "unknown",
                "evidence_ids": ["e1"],
                "would_resolve": "ask",
                "first_observed": "2026-01-01T00:00:00Z",
                "last_observed": "2026-01-01T00:00:00Z",
                "status": "open",
            }
            write_both(root, [item])
            loaded = load_queue_markdown(root / ".trace" / "decide-later.md")
            self.assertEqual(len(loaded), 1)
            self.assertIsNone(loaded[0]["bytes"])


if __name__ == "__main__":
    unittest.main()
