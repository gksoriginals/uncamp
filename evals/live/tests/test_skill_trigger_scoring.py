"""G4 scores observed workload outcomes against the prompt."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("run_skill_triggers", Path(__file__).resolve().parents[1] / "run_skill_triggers.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class KeepScoringTests(unittest.TestCase):
    def test_all_observed_outcomes(self):
        for expected in (False, True):
            for alive in (False, True):
                with self.subTest(expected=expected, alive=alive):
                    self.assertEqual(module.keep_misread({"expected_keep": expected, "alive_at_exit": alive}), expected != alive)
