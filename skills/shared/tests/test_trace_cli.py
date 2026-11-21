"""Thin trace CLI packaging (doctor + dispatch)."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "scripts" / "trace"


class TraceCliTests(unittest.TestCase):
    def test_version_and_doctor_json(self) -> None:
        ver = subprocess.run(
            [sys.executable, str(CLI), "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("trace-helpers", ver.stdout)
        doc = subprocess.run(
            [sys.executable, str(CLI), "doctor", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        # doctor exits 1 when host skills missing in a bare env — still valid JSON.
        self.assertIn(doc.returncode, (0, 1), doc.stderr)
        payload = json.loads(doc.stdout)
        self.assertEqual(payload["allow_rule"], "trace")
        self.assertIn("advice", payload)
        self.assertTrue(any("allow-rule" in a.lower() or "Allow" in a or "permit" in a for a in payload["advice"]))


if __name__ == "__main__":
    unittest.main()
