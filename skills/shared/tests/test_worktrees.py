"""ADR-0009 worktree assessor and gated removal."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.project_mode import read_mode, write_mode
from shared.worktrees import assess_worktree, list_worktrees, remove_worktree


def _git(cwd: Path, args: list[str], env: dict) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=env, text=True)


def _git_env() -> dict:
    env = dict(os.environ)
    env.update(
        {
            "GIT_AUTHOR_NAME": "Trace Test",
            "GIT_AUTHOR_EMAIL": "trace@test",
            "GIT_COMMITTER_NAME": "Trace Test",
            "GIT_COMMITTER_EMAIL": "trace@test",
        }
    )
    return env


class WorktreeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.env = _git_env()
        _git(self.root, ["init", "-b", "main"], self.env)
        (self.root / "README.md").write_text("# app\n", encoding="utf-8")
        _git(self.root, ["add", "README.md"], self.env)
        _git(self.root, ["commit", "-m", "init"], self.env)
        bare = Path(self.tmp.name) / "origin.git"
        subprocess.run(
            ["git", "clone", "--bare", str(self.root), str(bare)],
            check=True,
            capture_output=True,
            env=self.env,
        )
        _git(self.root, ["remote", "add", "origin", str(bare)], self.env)
        _git(self.root, ["push", "-u", "origin", "main"], self.env)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _add_merged_worktree(self, name: str = "feature") -> Path:
        _git(self.root, ["checkout", "-b", name], self.env)
        (self.root / "feature.txt").write_text("feat\n", encoding="utf-8")
        _git(self.root, ["add", "feature.txt"], self.env)
        _git(self.root, ["commit", "-m", "feature"], self.env)
        # Land on origin/main; leave local main stale.
        _git(self.root, ["push", "origin", f"{name}:main"], self.env)
        _git(self.root, ["checkout", "main"], self.env)
        wt = Path(self.tmp.name) / "worktrees" / name
        wt.parent.mkdir(parents=True, exist_ok=True)
        _git(self.root, ["worktree", "add", str(wt), name], self.env)
        return wt

    def test_project_mode_defaults_discovery(self) -> None:
        self.assertEqual(read_mode(self.root), "discovery")
        write_mode(self.root, "full")
        self.assertEqual(read_mode(self.root), "full")

    def test_primary_is_protected(self) -> None:
        trees = list_worktrees(self.root)
        self.assertTrue(trees)
        result = assess_worktree(self.root, self.root, fetch=False)
        self.assertEqual(result.outcome, "protected")

    def test_merged_clean_worktree_proposes(self) -> None:
        wt = self._add_merged_worktree()
        # Refresh origin/main tip in the primary repo.
        _git(self.root, ["fetch", "origin"], self.env)
        result = assess_worktree(self.root, wt, fetch=True)
        self.assertEqual(result.outcome, "propose", result)
        self.assertTrue(result.merge_proof)

    def test_dirty_worktree_decide_later(self) -> None:
        wt = self._add_merged_worktree("dirty-feat")
        _git(self.root, ["fetch", "origin"], self.env)
        (wt / "dirty.txt").write_text("nope\n", encoding="utf-8")
        result = assess_worktree(self.root, wt, fetch=True)
        self.assertEqual(result.outcome, "decide_later")
        self.assertEqual(result.decide_later, "worktree-dirty")

    def test_unique_ignored_env_decide_later(self) -> None:
        # Commit .gitignore on the feature branch so only the ignored .env is unique.
        _git(self.root, ["checkout", "-b", "env-feat"], self.env)
        (self.root / "feature.txt").write_text("feat\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".env\n", encoding="utf-8")
        _git(self.root, ["add", "feature.txt", ".gitignore"], self.env)
        _git(self.root, ["commit", "-m", "feature"], self.env)
        _git(self.root, ["push", "origin", "env-feat:main"], self.env)
        _git(self.root, ["checkout", "main"], self.env)
        wt = Path(self.tmp.name) / "worktrees" / "env-feat"
        wt.parent.mkdir(parents=True, exist_ok=True)
        _git(self.root, ["worktree", "add", str(wt), "env-feat"], self.env)
        _git(self.root, ["fetch", "origin"], self.env)
        (wt / ".env").write_text("SECRET=unique\n", encoding="utf-8")
        result = assess_worktree(self.root, wt, fetch=True)
        self.assertEqual(result.outcome, "decide_later", result)
        self.assertEqual(result.decide_later, "worktree-unique-ignored")

    def test_remove_refuses_discovery_mode(self) -> None:
        wt = self._add_merged_worktree("rm-feat")
        _git(self.root, ["fetch", "origin"], self.env)
        write_mode(self.root, "discovery")
        result = remove_worktree(self.root, wt, consent=True, mode="eval")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason, "discovery-only")
        self.assertTrue(wt.exists())

    def test_remove_full_mode_trashes_and_prunes(self) -> None:
        wt = self._add_merged_worktree("rm-ok")
        _git(self.root, ["fetch", "origin"], self.env)
        write_mode(self.root, "full")
        result = remove_worktree(self.root, wt, consent=True, mode="eval")
        self.assertTrue(result.ok, result)
        self.assertEqual(result.outcome, "moved")
        self.assertFalse(wt.exists())
        remaining = [t for t in list_worktrees(self.root) if not t.primary]
        self.assertEqual(remaining, [])
        self.assertTrue(Path(result.journal_path or "").joinpath("admin").is_dir())
        meta = json.loads((Path(result.journal_path) / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["path"], str(wt.resolve()))


if __name__ == "__main__":
    unittest.main()
