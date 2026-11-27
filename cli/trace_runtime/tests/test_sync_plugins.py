"""The checked-in plugin bundles and repository mirrors follow their sources."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


class PluginSyncTests(unittest.TestCase):
    def test_host_skill_mirrors_do_not_ship_tracectl_or_legacy_helper_commands(self):
        for root in (ROOT / ".agents/skills/trace_runtime",
                     ROOT / ".agents/plugins/trace/skills/trace_runtime"):
            scripts = root / "scripts"
            self.assertTrue((root / "mcp_server.py").is_file(), str(root))
            files = sorted(path.name for path in scripts.iterdir() if path.is_file())
            self.assertEqual(files, ["_runtime_path.py"], str(root))

    def test_generated_artifacts_are_current_or_in_protected_patch(self):
        with tempfile.TemporaryDirectory() as directory:
            patch = Path(directory) / "protected.patch"
            generate = subprocess.run(
                [sys.executable, str(ROOT / "scripts/sync_plugins.py"), "--out-patch", str(patch)],
                cwd=ROOT, capture_output=True, text=True,
            )
            self.assertEqual(generate.returncode, 0, generate.stdout + generate.stderr)
            check = subprocess.run(
                [sys.executable, str(ROOT / "scripts/sync_plugins.py"), "--check"],
                cwd=ROOT, capture_output=True, text=True,
            )
            drift = {line.split(":", 1)[0] for line in check.stderr.splitlines() if line}
            patch_paths = set(re.findall(r"^diff --git a/(\S+) b/", patch.read_text(), re.MULTILINE))
            protected_drift = {path for path in drift if path.startswith((".agents/", ".codex/"))}
            self.assertEqual(check.returncode, int(bool(drift)), check.stdout + check.stderr)
            self.assertTrue(all(path.startswith((".agents/", ".codex/", ".cursor/rules/")) for path in drift),
                            f"unprotected generated drift: {sorted(drift)}")
            self.assertEqual(protected_drift, patch_paths)
            if patch.stat().st_size:
                applicable = subprocess.run(
                    ["git", "apply", "--check", str(patch)], cwd=ROOT,
                    capture_output=True, text=True,
                )
                self.assertEqual(applicable.returncode, 0, applicable.stdout + applicable.stderr)
