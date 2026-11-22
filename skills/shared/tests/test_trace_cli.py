"""Thin tracectl packaging (doctor, helpers from temp home install)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
CLI_SRC = SHARED / "scripts" / "tracectl"


class TraceCliTests(unittest.TestCase):
    def test_version_and_doctor_json(self) -> None:
        ver = subprocess.run(
            [sys.executable, str(CLI_SRC), "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("trace-helpers", ver.stdout)
        self.assertIn("tracectl", ver.stdout)
        doc = subprocess.run(
            [sys.executable, str(CLI_SRC), "doctor", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertIn(doc.returncode, (0, 1), doc.stderr)
        payload = json.loads(doc.stdout)
        self.assertEqual(payload["allow_rule"], "tracectl")
        self.assertIn("advice", payload)

    def test_installed_cli_resolves_helpers_from_host_skills(self) -> None:
        """Simulate ~/.local/bin/tracectl without sibling full_pass.py (the live bug)."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            local_bin = home / ".local" / "bin"
            local_bin.mkdir(parents=True)
            dest = local_bin / "tracectl"
            shutil.copy2(CLI_SRC, dest)
            dest.chmod(0o755)
            # Host skill tree with real helpers (not next to the CLI).
            scripts = home / ".claude" / "skills" / "trace-shared" / "scripts"
            scripts.mkdir(parents=True)
            for name in ("full_pass.py", "_shared_path.py"):
                shutil.copy2(SHARED / "scripts" / name, scripts / name)
            # Shared package for full_pass imports.
            shared_pkg = home / ".claude" / "skills" / "trace-shared"
            for item in SHARED.iterdir():
                if item.name in {"scripts", "tests", "__pycache__"}:
                    continue
                target = shared_pkg / item.name
                if item.is_dir():
                    shutil.copytree(
                        item,
                        target,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"),
                    )
                elif item.is_file():
                    shutil.copy2(item, target)
            # _shared_path must find shared next to scripts' parent.
            env = os.environ.copy()
            env["HOME"] = str(home)
            env["PATH"] = f"{local_bin}:{env.get('PATH', '')}"
            # Project fixture
            project = home / "proj"
            project.mkdir()
            from shared.preferences import write_preferences

            write_preferences(project, mode="record_only", configured=True)
            (project / "dist").mkdir()
            (project / "dist" / "a.bin").write_bytes(b"\0" * 1024)
            proc = subprocess.run(
                [str(dest), "full-pass", "--json", "--project-root", str(project), "--no-drain"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertNotIn("missing helper script", proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload.get("needs_inventory"))
            self.assertEqual(payload.get("inventory_work"), [])
            self.assertIn("harness's available tools", payload.get("next", ""))


if __name__ == "__main__":
    unittest.main()
