"""Host profile metadata must load from the same packaged install definition."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "cli"))
from trace_runtime.install_manifest import SKILLS, bundle_files


class HostProfilePackageTests(unittest.TestCase):
    def test_installed_runtime_loads_host_profiles_from_package_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative, source in bundle_files(ROOT, SKILLS):
                if relative.startswith("trace_runtime/"):
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
            env = dict(os.environ, PYTHONPATH=str(root))
            result = subprocess.run(
                [sys.executable, "-c", "from trace_runtime.host_profiles import load_host_profiles; "
                 "p=load_host_profiles(); print(','.join(sorted(p))); print(','.join(p['cursor']['project_rules']))"],
                cwd=root, env=env, capture_output=True, text=True, check=True,
            )
            self.assertIn("codex", result.stdout.split(","))
            self.assertIn("cursor", result.stdout.split(","))
            self.assertIn(".cursor/rules/trace.mdc", result.stdout)
