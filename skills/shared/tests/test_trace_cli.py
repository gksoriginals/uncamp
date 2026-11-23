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
sys.path.insert(0, str(SHARED.parent))


class TraceCliTests(unittest.TestCase):
    def _assert_schema(self, name: str, payload: dict) -> None:
        schema = json.loads((SHARED / "contracts" / f"{name}.schema.json").read_text())
        self.assertEqual(payload.get("contract"), schema["properties"]["contract"]["const"])
        for key in schema["required"]:
            self.assertIn(key, payload)
        for key, rule in schema["properties"].items():
            if key not in payload or "type" not in rule:
                continue
            expected = rule["type"]
            valid = {"object": isinstance(payload[key], dict), "array": isinstance(payload[key], list),
                     "string": isinstance(payload[key], str), "integer": isinstance(payload[key], int) and not isinstance(payload[key], bool)}
            self.assertTrue(any(valid.get(item, False) for item in expected) if isinstance(expected, list) else valid.get(expected, True), f"{name}.{key}")

    def _contract_command(self, command: str, home: Path, *args: str, path: str | None = None):
        env = dict(os.environ, HOME=str(home), PATH=path or os.environ.get("PATH", ""))
        return subprocess.run([sys.executable, str(CLI_SRC), command, *args], capture_output=True,
                              text=True, check=False, env=env)

    def test_init_status_doctor_uninstall_contracts_and_rule_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir(); project = home / "project"; project.mkdir()
            cursor = home / ".cursor"; cursor.mkdir()
            # A host opt-out is honored without touching its settings.
            claude = home / ".claude"; claude.mkdir()
            optouts = home / ".trace" / "host-opt-outs.json"; optouts.parent.mkdir(); optouts.write_text('{"hosts":["claude"]}\n')
            auto = self._contract_command("init", home, "--host", "auto", "--dry-run", "--json")
            self.assertEqual(auto.returncode, 0, auto.stderr)
            if json.loads(auto.stdout)["hosts"]["claude"]["detected"]:
                self.assertTrue(any("skipped claude" in action for action in json.loads(auto.stdout)["actions"]))
            dry = self._contract_command("init", home, "--host", "cursor", "--project", str(project), "--dry-run", "--json")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertFalse((home / ".cursor" / "skills").exists())
            self.assertFalse((project / ".trace").exists())
            init = self._contract_command("init", home, "--host", "cursor", "--project", str(project), "--json")
            self.assertEqual(init.returncode, 0, init.stderr)
            installed = json.loads(init.stdout)
            self._assert_schema("init", installed)
            self.assertEqual((installed["contract"], installed["contract_version"]), ("trace.cli/init", "1.0"))
            self.assertTrue((home / ".cursor" / "skills" / "trace-shared" / "scripts" / "tracectl").is_file())
            self.assertTrue((project / ".trace" / "bin" / "tracectl").is_symlink())
            hook_config = home / ".codex" / "hooks.json"; hook_config.parent.mkdir(parents=True, exist_ok=True)
            hook_config.write_text('{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"user-command"}]}]}}\n')
            codex = self._contract_command("init", home, "--host", "codex", "--json")
            self.assertEqual(codex.returncode, 0, codex.stderr)
            self.assertIn("trace-hook", hook_config.read_text())
            self.assertIn("user-command", hook_config.read_text())
            rule = home / ".codex" / "AGENTS.md"
            original = "user instructions\n\n" + rule.read_text() + "\nuser suffix\n"
            rule.write_text(original)
            again = self._contract_command("init", home, "--host", "codex", "--json")
            self.assertEqual(again.returncode, 0, again.stderr)
            text = rule.read_text()
            self.assertEqual(text.count("trace-rule:start"), 1)
            self.assertTrue(text.startswith("user instructions\n\n"))
            doctor = self._contract_command("doctor", home, "--json")
            self.assertEqual(doctor.returncode, 0, doctor.stderr)
            self.assertEqual(json.loads(doctor.stdout)["contract"], "trace.cli/doctor")
            self._assert_schema("doctor", json.loads(doctor.stdout))
            status = self._contract_command("status", home, "--project", str(project), "--json")
            payload = json.loads(status.stdout)
            self.assertEqual(payload["contract"], "trace.cli/status")
            self._assert_schema("status", payload)
            self.assertIn("totals", payload)
            schema_dir = SHARED / "contracts"
            for name in ("init", "status", "doctor", "uninstall"):
                schema = json.loads((schema_dir / f"{name}.schema.json").read_text())
                self.assertIn("contract", schema["required"])
                self.assertEqual(schema["properties"]["contract"]["const"], f"trace.cli/{name}")
            # The fake `swift` boundary redirects the macOS Trash operation into this fixture.
            fakebin = home / "test-tools"; fakebin.mkdir()
            swift = fakebin / "swift"
            swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).resolve(); h=Path(os.environ['HOME']).resolve(); assert s.is_relative_to(h)\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
            swift.chmod(0o755)
            uninstall = self._contract_command("uninstall", home, "--host", "cursor", "--project", str(project), "--json", path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(uninstall.returncode, 0, uninstall.stderr + uninstall.stdout)
            removed = json.loads(uninstall.stdout)
            self.assertEqual(removed["contract"], "trace.cli/uninstall")
            self._assert_schema("uninstall", removed)
            self.assertTrue((project / ".trace" / "memory").exists() or (project / ".trace").exists())
            self.assertEqual(list(claude.iterdir()), [])
            removed_codex = self._contract_command("uninstall", home, "--host", "codex", "--json", path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(removed_codex.returncode, 0, removed_codex.stderr)
            self.assertEqual(rule.read_text(), "user instructions\n\n\n\nuser suffix\n")
            self.assertNotIn("trace-hook", hook_config.read_text())
            self.assertIn("user-command", hook_config.read_text())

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
            env["PATH"] = f"{Path(sys.executable).parent}:{local_bin}:{env.get('PATH', '')}"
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
