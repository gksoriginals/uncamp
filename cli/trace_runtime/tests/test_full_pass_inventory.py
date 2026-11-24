"""full_pass marks first inventory without imposing a Trace discovery tool."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SHARED.parent))

from trace_runtime.preferences import write_preferences


class FullPassInventoryTests(unittest.TestCase):
    def test_empty_items_hands_inventory_to_harness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="default", configured=True)
            (root / "dist").mkdir()
            (root / "dist" / "out.bin").write_bytes(b"\0" * 4096)
            script = SHARED / "scripts" / "full_pass.py"
            proc = subprocess.run(
                [sys.executable, str(script), "--json", "--project-root", str(root), "--no-drain"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["needs_inventory"])
            self.assertEqual(payload["items"], [])
            self.assertEqual(payload.get("inventory_work"), [])
            self.assertFalse((root / ".trace" / "find-signals.json").exists())
            next_text = payload.get("next") or ""
            self.assertIn("not finished Trace work", next_text)
            self.assertIn("tracectl record", next_text)
            self.assertIn("First inventory required", next_text)
            self.assertIn("harness's available tools", next_text)
            # Recording lead is mode-neutral; removal is a separate clause.
            self.assertIn("Removals (separate", next_text)

    def test_record_only_uses_same_recording_lead(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_preferences(root, mode="record_only", configured=True)
            (root / "build").mkdir()
            (root / "build" / "a.o").write_bytes(b"\0" * 1024)
            script = SHARED / "scripts" / "full_pass.py"
            proc = subprocess.run(
                [sys.executable, str(script), "--json", "--project-root", str(root), "--no-drain"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            next_text = payload.get("next") or ""
            self.assertIn("Find, decide, and record Item / Actions", next_text)
            self.assertIn("record_only forbids Trash", next_text)


if __name__ == "__main__":
    unittest.main()
