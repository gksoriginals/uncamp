#!/usr/bin/env python3
"""Linked worktree assess + eval Trash helper."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent)); import fake_host_tools  # noqa: E402,F401  (fake uv/claude on PATH)

from trace_runtime.trash import assess_linked_worktree, trash_linked_worktree  # noqa: E402


def _git(cwd: Path, args: list[str], env: dict) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=env, text=True)


class WorktreeTrashTests(unittest.TestCase):
    def test_assess_and_eval_trash(self) -> None:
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
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            wt = Path(tmp) / "wt"
            _git(primary, ["worktree", "add", str(wt), "HEAD"], env)
            assessment = assess_linked_worktree(wt, project_root=primary)
            self.assertTrue(assessment["ok"], assessment)
            result = trash_linked_worktree(
                wt,
                project_root=primary,
                expected_fingerprint=assessment["fingerprint"],
                consent=True,
                mode="eval",
            )
            self.assertTrue(result["ok"])
            self.assertFalse(wt.exists())
            listed = subprocess.run(
                ["git", "-C", str(primary), "worktree", "list"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertNotIn(str(wt), listed)

    def test_differing_env_blocks_as_unique_ignored(self) -> None:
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
            (primary / ".gitignore").write_text(".env\n", encoding="utf-8")
            _git(primary, ["add", "README.md", ".gitignore"], env)
            _git(primary, ["commit", "-m", "i"], env)
            (primary / ".env").write_text("SECRET=primary\n", encoding="utf-8")
            wt = Path(tmp) / "wt"
            _git(primary, ["worktree", "add", str(wt), "HEAD"], env)
            (wt / ".env").write_text("SECRET=worktree\n", encoding="utf-8")
            assessment = assess_linked_worktree(wt, project_root=primary)
            self.assertFalse(assessment["ok"])
            self.assertIn("worktree-unique-ignored", assessment["blockers"])
            self.assertTrue(any(".env" in row for row in assessment["unique_ignored"]))

    def test_local_only_repo_unpushed_is_na(self) -> None:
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
            wt = Path(tmp) / "wt"
            _git(primary, ["worktree", "add", "-b", "feature", str(wt), "HEAD"], env)
            (wt / "extra.txt").write_text("y\n", encoding="utf-8")
            _git(wt, ["add", "extra.txt"], env)
            _git(wt, ["commit", "-m", "local"], env)
            assessment = assess_linked_worktree(wt, project_root=primary)
            self.assertEqual(assessment["unpushed"]["status"], "n/a")
            self.assertNotIn("worktree-unpushed", assessment.get("blockers") or [])
            self.assertNotIn("worktree-unpushed-unknown", assessment.get("blockers") or [])


if __name__ == "__main__":
    unittest.main()
