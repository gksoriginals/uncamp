"""The checked-in plugin bundles and repository mirrors follow their sources."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class PluginSyncTests(unittest.TestCase):
    def test_checked_in_artifacts_are_current(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/sync_plugins.py"), "--check"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
