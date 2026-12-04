"""Plugin packaging generates installable bundles, not repository mirrors."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("sync_plugins", ROOT / "scripts/sync_plugins.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class PluginSyncTests(unittest.TestCase):
    def test_artifacts_are_installable_bundles_only(self):
        artifacts = module.bundle_artifacts()
        self.assertTrue(artifacts)
        self.assertTrue(all(path.parts[:2] == ("build", "plugins") for path in artifacts))
        self.assertTrue(any(path.name == "plugin.json" for path in artifacts))
