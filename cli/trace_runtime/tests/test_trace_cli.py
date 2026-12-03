"""Thin tracectl packaging (doctor, helpers from temp home install)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SHARED = Path(__file__).resolve().parents[1]
CLI_SRC = SHARED / "scripts" / "tracectl"
sys.path.insert(0, str(SHARED.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent)); import fake_host_tools  # noqa: E402,F401  (fake uv/claude on PATH)
from trace_runtime.cli_contract import (CLI_CONTRACT_SCHEMAS, CLI_ERROR_SCHEMA, CONTRACT_VERSION, HOSTS, _configure_project_rules,
                                 _doctor_state, detect_hosts, init_hosts, RULE_TEXT)  # noqa: E402
from trace_runtime.install_manifest import SKILLS, bundle_files  # noqa: E402


class TraceCliTests(unittest.TestCase):
    def test_both_installers_share_one_packaged_project_rule(self) -> None:
        rule = (REPO / "agent-rules" / "project-rule.md").read_text(encoding="utf-8").strip()
        self.assertEqual(RULE_TEXT, rule)
        self.assertFalse((REPO / "agent-rules" / "cli-project-rule.md").exists())
        packaged = [name for name, _ in bundle_files(REPO, SKILLS)
                    if name.startswith("trace_runtime/agent-rules/")]
        self.assertEqual(packaged, ["trace_runtime/agent-rules/project-rule.md"])

    def _fixture_trash_path(self, home: Path) -> str:
        tools = home / "test-tools"; tools.mkdir(exist_ok=True)
        swift = tools / "swift"
        swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).absolute(); h=Path(os.environ['HOME']).resolve()\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
        swift.chmod(0o755)
        return f"{tools}:{os.environ.get('PATH', '')}"

    def test_host_detection_checks_user_applications_and_claude_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            (home / ".claude").mkdir(parents=True)
            user_app = home / "Applications" / "Zed.app"
            user_app.mkdir(parents=True)
            detected = detect_hosts(home, app_root=base / "System Applications")
            self.assertTrue(detected["claude"]["detected"])
            self.assertEqual(detected["claude"]["config_dir"], str(home / ".claude"))
            self.assertIn(str(user_app), detected["zed"]["apps"])

    def test_source_cli_exposes_only_app_and_installer_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for command in ("items", "record"):
                result = subprocess.run([sys.executable, str(CLI_SRC), command, "--help"],
                                        cwd=tmp, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Agent operations use the Trace MCP server", result.stderr)
            help_text = subprocess.run([sys.executable, str(CLI_SRC), "--help"],
                                       capture_output=True, text=True, check=True, cwd=tmp).stdout
            self.assertNotIn("full-pass", help_text)
            self.assertIn("init, status, doctor, uninstall, projects, guidance", help_text)

    def test_app_action_routes_use_trace_cli_commands(self) -> None:
        app = SHARED.parents[1] / "app" / "Trace"
        app_model = (app / "AppModel.swift").read_text(encoding="utf-8")
        client = (app / "Services" / "TraceCLIClient.swift").read_text(encoding="utf-8")
        item_update = (app / "Services" / "ItemMemoryUpdate.swift").read_text(encoding="utf-8")
        self.assertIn('"init"', app_model)
        self.assertIn('"uninstall"', app_model)
        self.assertIn('updateDiscovery("dismiss"', app_model)
        self.assertIn('updateDiscovery("restore"', app_model)
        self.assertIn('updateDiscovery("untrack"', app_model)
        self.assertIn('scanProjects()', app_model)
        self.assertIn('["projects", action, "--path", path, "--json"]', client)
        self.assertIn('"prefs", "suppress-item"', app_model)
        self.assertIn('"guidance", "set"', item_update)
        self.assertIn('environment["TRACE_APP_CLIENT"] = "1"', client)

    def test_app_client_does_not_route_through_project_local_cli_shim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            home.mkdir()
            project = base / "project"
            shim = project / ".trace" / "bin" / "tracectl"
            shim.parent.mkdir(parents=True)
            marker = base / "project-shim-was-called"
            shim.write_text(f"#!/bin/sh\ntouch {marker}\nexit 91\n", encoding="utf-8")
            shim.chmod(0o755)
            env = dict(os.environ, HOME=str(home), TRACE_APP_CLIENT="1")
            result = subprocess.run(
                [sys.executable, str(CLI_SRC), "status", "--project", str(project), "--json"],
                cwd=project, env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(json.loads(result.stdout)["contract"], "trace.cli/status")
            self.assertFalse(marker.exists(), "The app must use the runtime bundled with its own release")

    def _assert_schema(self, name: str, payload: dict) -> None:
        schema = CLI_CONTRACT_SCHEMAS[name]
        for key in schema["required"]:
            self.assertIn(key, payload)
        for key, rule in schema["properties"].items():
            if "const" in rule:
                self.assertEqual(payload.get(key), rule["const"], f"{name}.{key}")
            if "enum" in rule and key in payload:
                self.assertIn(payload[key], rule["enum"], f"{name}.{key}")
            if key not in payload or "type" not in rule:
                continue
            expected = rule["type"]
            valid = {"object": isinstance(payload[key], dict), "array": isinstance(payload[key], list),
                     "string": isinstance(payload[key], str), "integer": isinstance(payload[key], int) and not isinstance(payload[key], bool)}
            self.assertTrue(any(valid.get(item, False) for item in expected) if isinstance(expected, list) else valid.get(expected, True), f"{name}.{key}")

    def _contract_command(self, command: str, home: Path, *args: str, path: str | None = None,
                          cwd: Path | None = None):
        env = dict(os.environ, HOME=str(home), PATH=path or os.environ.get("PATH", ""))
        return subprocess.run([sys.executable, str(CLI_SRC), command, *args], capture_output=True,
                              text=True, check=False, env=env, cwd=cwd)

    def test_init_from_project_working_directory_uses_repository_package_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"; home.mkdir()
            project = root / "project"; project.mkdir()
            result = self._contract_command("init", home, "--host", "cursor", "--json", cwd=project)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertFalse((home / ".cursor/skills/trace_runtime/scripts/tracectl").exists())
            self.assertTrue((home / ".local/bin/tracectl").is_file())
            self.assertTrue((home / ".cursor/plugins/local/trace/hooks/enqueue.py").is_file())

    def test_global_init_does_not_route_through_a_project_runtime_shim(self) -> None:
        canonical = (REPO / "agent-rules/project-rule.md").read_text(encoding="utf-8").strip()
        marker = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->(.*?)<!-- trace-rule:end -->", re.S)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"; home.mkdir()
            project = root / "project"; project.mkdir()
            runtime_cli = project / ".trace/skills/trace_runtime/scripts/tracectl"
            runtime_cli.parent.mkdir(parents=True)
            runtime_cli.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
            shim = project / ".trace/bin/tracectl"
            shim.parent.mkdir(parents=True)
            shim.symlink_to(runtime_cli)
            result = self._contract_command("init", home, "--host", "claude", "--json", cwd=project)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            installed_rule = home / ".claude/CLAUDE.md"
            self.assertEqual([value.strip() for value in marker.findall(installed_rule.read_text())], [canonical])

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
            # Hooks run the shared runtime's interpreter, which outlives any uv cache cleanup.
            runtime_python = str(home / ".trace" / "runtime" / "venv" / "bin" / "python")
            project_hooks = json.loads((project / ".cursor" / "hooks.json").read_text())
            self.assertIn(runtime_python, json.dumps(project_hooks))
            global_hooks = json.loads((home / ".cursor" / "hooks.json").read_text())
            self.assertIn(runtime_python, json.dumps(global_hooks))
            installed = json.loads(init.stdout)
            self._assert_schema("init", installed)
            self.assertEqual((installed["contract"], installed["contract_version"]), ("trace.cli/init", CONTRACT_VERSION))
            self.assertFalse((home / ".cursor" / "skills" / "trace_runtime" / "scripts" / "tracectl").exists())
            self.assertTrue((home / ".local" / "bin" / "tracectl").is_file())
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
            self.assertEqual(set(CLI_CONTRACT_SCHEMAS), {"init", "status", "doctor", "uninstall", "prefs", "projects", "guidance"})
            self.assertEqual(CONTRACT_VERSION, "1.4")
            for name, schema in CLI_CONTRACT_SCHEMAS.items():
                self.assertIn("contract", schema["required"])
                self.assertEqual(schema["properties"]["contract"]["const"], f"trace.cli/{name}")
                self.assertIn("contract_version", schema["required"])
                self.assertEqual(schema["properties"]["contract_version"]["const"], CONTRACT_VERSION)
            # The fake `swift` boundary redirects the macOS Trash operation into this fixture.
            fakebin = home / "test-tools"; fakebin.mkdir()
            swift = fakebin / "swift"
            swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).absolute(); h=Path(os.environ['HOME']).resolve(); assert s.resolve().is_relative_to(h)\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
            swift.chmod(0o755)
            uninstall = self._contract_command("uninstall", home, "--host", "cursor", "--project", str(project), "--json", path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(uninstall.returncode, 0, uninstall.stderr + uninstall.stdout)
            removed = json.loads(uninstall.stdout)
            self.assertEqual(removed["contract"], "trace.cli/uninstall")
            self._assert_schema("uninstall", removed)
            self.assertTrue((project / ".trace" / "memory").exists() or (project / ".trace").exists())
            self.assertEqual(list(claude.rglob("*")), [])
            removed_codex = self._contract_command("uninstall", home, "--host", "codex", "--json", path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(removed_codex.returncode, 0, removed_codex.stderr)
            self.assertEqual(rule.read_text(), "user instructions\n\n\n\nuser suffix\n")
            self.assertNotIn("trace-hook", hook_config.read_text())
            self.assertIn("user-command", hook_config.read_text())

    def test_project_init_repairs_from_source_after_install_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir()
            project = base / "repo"; project.mkdir()

            def init_project():
                result = self._contract_command("init", home, "--project", str(project), "--host", "codex",
                                                "--mode", "local", "--json")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertEqual(json.loads(result.stdout)["status"], "installed")
                self.assertTrue((project / ".trace" / "hooks" / "enqueue.py").is_file())

            init_project()
            init_project()  # Existing project shim must still resolve the source checkout.
            removed = self._contract_command("uninstall", home, "--project", str(project), "--json",
                                             path=self._fixture_trash_path(home))
            self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
            self.assertTrue((project / ".trace").is_dir())
            init_project()  # Repair after uninstall retains protected .trace state.

            shell_project = base / "shell-project"; shell_project.mkdir()
            for _ in range(2):
                result = subprocess.run(["bash", str(REPO / "scripts" / "install-skills.sh"), "--project",
                                         str(shell_project), "--host", "codex", "--mode", "local"],
                                        capture_output=True, text=True, check=False,
                                        env=dict(os.environ, HOME=str(home), PYTHON=sys.executable))
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertTrue((shell_project / ".trace" / "hooks" / "enqueue.py").is_file())

    def test_project_uninstall_removes_only_trace_created_install_surfaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir(); project = home / "repo"; project.mkdir()
            original = project / "AGENTS.local.md"
            original.write_text("My instructions\n")
            for host in ("codex", "cursor", "claude"):
                installed = self._contract_command("init", home, "--project", str(project), "--host", host,
                                                   "--mode", "local", "--json")
                self.assertEqual(installed.returncode, 0, installed.stderr + installed.stdout)
            self.assertTrue((project / ".trace" / "skills" / "trace_runtime" / "scripts" / "tracectl").is_file())
            fakebin = home / "test-tools"; fakebin.mkdir()
            swift = fakebin / "swift"
            swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).absolute(); h=Path(os.environ['HOME']).resolve(); assert s.resolve().is_relative_to(h)\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
            swift.chmod(0o755)
            removed = self._contract_command("uninstall", home, "--project", str(project), "--json",
                                             path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
            for relative in (".trace/bin", ".trace/hooks", ".trace/skills", ".cursor/rules/trace.mdc",
                             ".claude/settings.local.json", ".claude/rules/trace.md", "CLAUDE.local.md", ".codex"):
                path = project / relative
                self.assertFalse(path.exists(), relative + (": " + repr(path.read_text()) if path.is_file() else ""))
            self.assertTrue(original.read_text().startswith("My instructions\n"))
            self.assertNotIn("trace-rule:start", original.read_text())
            self.assertTrue((project / ".trace" / "preferences.json").is_file())

    def test_doctor_after_reinstall_is_current_and_reports_missing_hooks_consistently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            (home / ".codex").mkdir()
            (home / ".gemini" / "config").mkdir(parents=True)
            for _ in range(2):
                result = self._contract_command("init", home, "--host", "codex", "--json")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            result = self._contract_command("doctor", home, "--json")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["hosts"]["codex"]["hooks"], "configured")
            self.assertNotEqual(payload["hosts"]["codex"]["tier"], "stale")
            self.assertFalse(any("codex" in item and "stale" in item for item in payload["missing"]))
            for host in ("gemini", "antigravity"):
                row = payload["hosts"][host]
                if any("lifecycle hooks missing" in item for item in row["missing"]):
                    self.assertEqual(row["hooks"], "missing")
            text = self._contract_command("doctor", home)
            self.assertEqual(text.stdout.splitlines()[0], f"tracectl doctor: {payload['status']}")
            self.assertEqual(text.returncode, result.returncode)

    def test_global_uninstall_removes_only_files_init_created(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            (home / ".claude").mkdir(parents=True); (home / ".codex").mkdir()
            user_settings = home / ".claude" / "settings.json"
            user_settings.write_text(json.dumps({"theme": "dark"}) + "\n")
            env = {"TRACE_INSTALL_TRASH_ROOT": str(Path(tmp) / "trash"), "TRACE_DISABLED_HOSTS": ""}
            with mock.patch.dict(os.environ, env):
                for host in ("claude", "codex"):
                    result = self._contract_command("init", home, "--host", host, "--json")
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertTrue((home / ".codex" / "hooks.json").is_file())
                result = self._contract_command("uninstall", home, "--host", "codex", "--json")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertFalse((home / ".codex" / "hooks.json").exists())
                self.assertTrue((home / ".trace" / "bin" / "trace-hook").is_file())
                result = self._contract_command("uninstall", home, "--host", "claude", "--json")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(json.loads(user_settings.read_text())["theme"], "dark")
            leftovers = [str(path.relative_to(home)) for path in home.rglob("*")
                         if path.is_file() and ("trace-hook" in path.read_text(errors="ignore")
                                                or not path.read_text(errors="ignore").strip())]
            self.assertEqual(leftovers, [])
            self.assertFalse((home / ".trace" / "hooks" / "enqueue.py").exists())

    def test_uninstall_keeps_identical_mcp_entry_that_preceded_trace_install(self) -> None:
        from trace_runtime.mcp_config import configure
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            self.assertIn("configured", configure("codex", home))
            installed = self._contract_command("init", home, "--host", "codex", "--json")
            self.assertEqual(installed.returncode, 0, installed.stderr + installed.stdout)
            manifest = json.loads((home / ".trace/install-manifest.json").read_text())
            self.assertNotIn("codex", manifest["mcp_hosts"])
            removed = self._contract_command("uninstall", home, "--host", "codex", "--json")
            self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
            config = tomllib.loads((home / ".codex/config.toml").read_text())
            self.assertIn("trace_runtime.mcp_server", config["mcp_servers"]["trace"]["args"])

    def test_mcp_prerequisite_fails_before_writing_host_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            with mock.patch("trace_runtime.runtime_env.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "requires uv"):
                    init_hosts(["claude"], home, dry_run=False)
            self.assertFalse((home / ".claude/settings.json").exists())
            self.assertFalse((home / ".trace-plugins").exists())
            self.assertFalse((home / ".trace/install-manifest.json").exists())

    def test_project_uninstall_keeps_index_readable(self) -> None:
        from trace_runtime.cli_contract import _unregister_project
        from trace_runtime.project_root import load_index, upsert_project

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            project = base / "repo"
            index = home / ".trace" / "index.md"
            project.mkdir(parents=True)
            upsert_project(index, project_id="repo-test", memory_dir=project / ".trace" / "memory",
                           display_name="repo", roots=[str(project)])

            _unregister_project(home, project)

            self.assertEqual(load_index(index)["projects"], [])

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

    def test_project_preferences_json_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            project = home / "project"; project.mkdir()
            commands = [
                ("set-mode", "--mode", "record_only"),
                ("suppress", "--location", "/fixture/repo/build", "--name", "Build outputs"),
                ("keep-workload", "--kind", "preview"),
            ]
            for action, *args in commands:
                result = self._contract_command("prefs", home, action, "--project", str(project), *args, "--json")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                payload = json.loads(result.stdout)
                self._assert_schema("prefs", payload)
                self.assertEqual(payload["contract_version"], CONTRACT_VERSION)
            result = self._contract_command("prefs", home, "get", "--project", str(project), "--json")
            payload = json.loads(result.stdout)
            self.assertEqual(payload["preferences"]["mode"], "record_only")
            self.assertEqual(payload["preferences"]["suppressed_items"][0]["location"], "/fixture/repo/build")
            self.assertEqual(payload["preferences"]["keep_workload_kinds"], ["preview"])
            restored = self._contract_command("prefs", home, "unsuppress", "--project", str(project),
                                              "--location", "/fixture/repo/build", "--json")
            self.assertEqual(restored.returncode, 0, restored.stderr)
            self.assertEqual(json.loads(restored.stdout)["preferences"]["suppressed_items"], [])

    def test_app_preferences_discovery_status_and_memory_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir()
            root = base / "repo"; (root / ".git").mkdir(parents=True)
            memory = root / ".trace" / "memory"
            memory.mkdir(parents=True)
            event = {"schema_version": 2, "event_id": "item-a", "event_type": "item_instruction",
                     "what": {"id": "stable-a", "kind": "builds", "name": "Build output", "location": str(root / "build")},
                     "recommendations": [{"situation": "While review is active", "recommendation": "Keep the output available.",
                         "scope": "Exact build output.", "conditions": ["Review is active."],
                         "rechecks": ["Confirm the review still needs it."], "evidence": "The active review consumes it.",
                         "sources": ["review config"]}], "claim": "observed",
                     "agent": {"harness": "codex", "session_id": "test"}, "project": {"id": "repo"},
                     "created": {"at": "2026-11-23T00:00:00Z", "source": "observed"},
                     "correction_of": None}
            from trace_runtime.memory import write_events_markdown
            write_events_markdown(memory, [event])
            seeded = self._contract_command("prefs", home, "app-set", "--key", "project_roots",
                                            "--value", json.dumps([str(root)]), "--json")
            self.assertEqual(seeded.returncode, 0, seeded.stderr)
            self.assertEqual(json.loads(seeded.stdout)["preferences"]["project_roots"], [str(root)])
            discoveries = self._contract_command("projects", home, "scan", "--json")
            self.assertEqual(discoveries.returncode, 0, discoveries.stderr)
            self.assertEqual(Path(json.loads(discoveries.stdout)["discoveries"][0]["path"]), root.resolve())
            dismissed = self._contract_command("projects", home, "dismiss", "--path", str(root), "--json")
            self.assertEqual(dismissed.returncode, 0, dismissed.stderr)
            self.assertEqual(json.loads(self._contract_command("projects", home, "scan", "--json").stdout)["discoveries"], [])
            registered = self._contract_command("init", home, "--host", "cursor", "--project", str(root), "--dry-run", "--json")
            self.assertEqual(registered.returncode, 0, registered.stderr)
            index = home / ".trace" / "index.md"
            from trace_runtime.project_root import upsert_project
            upsert_project(index, project_id="repo", memory_dir=memory, roots=[str(root)], display_name="repo")
            status = self._contract_command("status", home, "--project", str(root), "--json")
            payload = json.loads(status.stdout)
            self.assertEqual(payload["contract_version"], CONTRACT_VERSION)
            self.assertNotIn("events", payload)
            self.assertLessEqual(len(payload["activity"]), 200)
            self.assertTrue(all("event" not in row for row in payload["activity"]))
            self.assertEqual(payload["items"][0]["id"], "stable-a")
            recommendations_json = json.dumps([{"situation": "After review", "recommendation": "Keep available.",
                "scope": str(root / "build"), "conditions": [], "rechecks": ["Confirm review ended."],
                "evidence": "The review uses this output.", "sources": ["review config"]}])
            update = self._contract_command("guidance", home, "set", "--project", str(root), "--item", "stable-a",
                                            "--base-event-id", "item-a", "--recommendations-json", recommendations_json, "--json")
            self.assertEqual(update.returncode, 0, update.stderr)
            self.assertEqual(json.loads(update.stdout)["status"], "saved")
            missing = self._contract_command("guidance", home, "set", "--project", str(root), "--item", "missing",
                                             "--base-event-id", "item-a", "--recommendations-json", recommendations_json, "--json")
            self.assertEqual(missing.returncode, 2)
            error = json.loads(missing.stdout)
            self.assertEqual(error, {"contract": "trace.cli/guidance", "contract_version": CONTRACT_VERSION,
                                     "status": "error", "error": {"code": "item_not_found",
                                                                         "message": "item not found: missing"}})
            self.assertEqual(set(error["error"]), set(CLI_ERROR_SCHEMA["required"]))
            self.assertEqual(CLI_CONTRACT_SCHEMAS["guidance"]["$defs"]["error"], CLI_ERROR_SCHEMA)

    def test_status_activity_is_compact_and_single_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir()
            root = base / "repo"; (root / ".trace" / "memory").mkdir(parents=True)
            events = [{
                "schema_version": 1, "event_id": f"event-{index}", "event_type": "cleanup_proposal",
                "claim": "verified", "proposal": {"action": "move_to_trash", "reason": "Build complete"},
                "what": {"id": f"build-{index}", "kind": "builds", "name": "Build output",
                         "location": str(root / f"build-{index}"), "bytes": 1024,
                         "completeness": "known"},
                "why": "Generated output from a finished local build.",
                "agent": {"harness": "codex", "session_id": "test"},
                "project": {"id": "repo", "consumers": ["a", "b"]},
                "created": {"at": f"2026-11-23T00:{index:02d}:00Z", "source": "observed"},
                "evidence_ids": [f"evidence-{index}"], "can_go_when": "After review", "correction_of": None,
            } for index in range(50)]
            from trace_runtime.memory import write_events_markdown
            from trace_runtime.cli_contract import status_payload
            write_events_markdown(root / ".trace" / "memory", events)
            payload = status_payload(home, root)
            self.assertNotIn("events", payload)
            self.assertEqual(len(payload["activity"]), 50)
            self.assertTrue(all("event" not in row for row in payload["activity"]))
            self.assertTrue(all("evidence_ids" not in row and "can_go_when" not in row
                                for row in payload["activity"]))
            old_activity = [{
                "event_id": event.get("event_id"), "event_type": event.get("event_type"),
                "title": (event.get("what") or {}).get("name") or event.get("event_type"),
                "detail": event.get("action") or event.get("why"),
                "at": (event.get("created") or {}).get("at"),
                "path": (event.get("what") or {}).get("location"), "project": str(root), "event": event,
            } for event in events]
            old_bytes = len(json.dumps({"activity": old_activity, "events": [
                {**event, "trace_project_root": str(root)} for event in events
            ]}, ensure_ascii=False).encode())
            new_bytes = len(json.dumps({"activity": payload["activity"]}, ensure_ascii=False).encode())
            print(f"Status activity fixture (50 events): {old_bytes} -> {new_bytes} bytes")
            self.assertLess(new_bytes, old_bytes)

    def test_project_only_init_and_uninstall_keep_global_cli_installation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir(); project = base / "repo"; project.mkdir()
            init = self._contract_command("init", home, "--host", "cursor", "--project", str(project),
                                          "--project-only", "--mode", "local", "--json")
            self.assertEqual(init.returncode, 0, init.stderr)
            self.assertTrue((project / ".trace" / "preferences.json").is_file())
            self.assertFalse((home / ".local" / "bin" / "tracectl").exists())
            uninstall = self._contract_command("uninstall", home, "--project", str(project), "--json",
                                               path=self._fixture_trash_path(home))
            self.assertEqual(uninstall.returncode, 0, uninstall.stderr + uninstall.stdout)
            self.assertFalse(json.loads(self._contract_command("status", home, "--json").stdout)["projects"])
            self.assertFalse((home / ".local" / "bin" / "tracectl").exists())

    def test_installed_cli_rejects_agent_helper_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            local_bin = home / ".local" / "bin"
            local_bin.mkdir(parents=True)
            dest = local_bin / "tracectl"
            shutil.copy2(CLI_SRC, dest)
            dest.chmod(0o755)
            # Runtime and skills are installed in the host tree, but agent operations use MCP.
            scripts = home / ".claude" / "skills" / "trace_runtime" / "scripts"
            scripts.mkdir(parents=True)
            for name in ("_runtime_path.py",):
                shutil.copy2(SHARED / "scripts" / name, scripts / name)
            # Private CLI package for the installed helper imports.
            skills_root = home / ".claude" / "skills"
            from trace_runtime.install_manifest import bundle_files
            for relative, source in bundle_files(REPO, ("trace-hygienic-setup", "trace-session-end", "trace-memory-writer", "trace"),
                                                include_cli_shim=False):
                target = skills_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            # Runtime-path discovery must find the package beside installed scripts.
            env = os.environ.copy()
            env["HOME"] = str(home)
            env["PATH"] = f"{Path(sys.executable).parent}:{local_bin}:{env.get('PATH', '')}"
            project = home / "proj"
            project.mkdir()
            proc = subprocess.run(
                [str(dest), "items", "--json"],
                capture_output=True,
                text=True,
                env=env,
                cwd=home,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Agent operations use the Trace MCP server", proc.stderr)

    def test_persistent_host_disable_enable_and_user_removed_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir(); (home / ".cursor").mkdir()
            disabled = self._contract_command("init", home, "--disable-host", "cursor", "--json")
            self.assertEqual(disabled.returncode, 0, disabled.stderr)
            self.assertEqual(json.loads(disabled.stdout)["hosts"]["cursor"]["tier"], "disabled")
            auto = self._contract_command("init", home, "--host", "auto", "--dry-run", "--json")
            self.assertFalse(any("cursor skill" in line for line in json.loads(auto.stdout)["actions"]))
            doctor = json.loads(self._contract_command("doctor", home, "--json").stdout)
            self.assertTrue(any("cursor is disabled" in advice for advice in doctor["advice"]))
            self.assertFalse(any(item.startswith("cursor:") for item in doctor["missing"]))
            enabled = self._contract_command("init", home, "--enable-host", "cursor", "--json")
            self.assertEqual(enabled.returncode, 0, enabled.stderr)
            install = self._contract_command("init", home, "--host", "cursor", "--json")
            self.assertEqual(install.returncode, 0, install.stderr)
            shutil.rmtree(home / ".cursor" / "skills")
            (home / ".cursor" / "hooks.json").unlink(missing_ok=True)
            shutil.rmtree(home / ".cursor" / "plugins", ignore_errors=True)
            removed = json.loads(self._contract_command("status", home, "--json").stdout)
            self.assertEqual(removed["hosts"]["cursor"]["tier"], "disabled")
            self.assertIn("removed by the user", removed["hosts"]["cursor"]["disabled_reason"])
            auto_again = json.loads(self._contract_command("init", home, "--host", "auto", "--dry-run", "--json").stdout)
            self.assertFalse(any("cursor skill" in line for line in auto_again["actions"]))
            doctor = json.loads(self._contract_command("doctor", home, "--json").stdout)
            self.assertTrue(any("user" in advice and "cursor" in advice for advice in doctor["advice"]))

    def test_documented_host_rules_and_hook_shims_are_installed_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            (home / ".gemini").mkdir()
            for host, rule, hook in (("gemini", ".gemini/GEMINI.md", ".gemini/settings.json"),
                                     ("copilot", ".copilot/copilot-instructions.md", ".copilot/hooks/trace.json"),
                                     ("kiro", ".kiro/steering/trace.md", ".kiro/hooks/trace.json"),
                                     ("opencode", ".config/opencode/AGENTS.md", ".config/opencode/plugins/trace.js")):
                first = self._contract_command("init", home, "--host", host, "--json")
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertIn("trace-rule:start", (home / rule).read_text())
                self.assertIn("trace-hook", (home / hook).read_text())
                again = self._contract_command("init", home, "--host", host, "--json")
                self.assertEqual(again.returncode, 0, again.stderr)
                self.assertEqual((home / rule).read_text().count("trace-rule:start"), 1)
            gemini_hooks = json.loads((home / ".gemini/settings.json").read_text())["hooks"]
            for event in ("SessionStart", "SessionEnd"):
                self.assertNotIn("matcher", gemini_hooks[event][0])
            antigravity = self._contract_command("init", home, "--host", "antigravity", "--json")
            self.assertEqual(antigravity.returncode, 0, antigravity.stderr + antigravity.stdout)
            ag_hooks = json.loads((home / ".gemini/config/hooks.json").read_text())["hooks"]
            self.assertNotIn("matcher", ag_hooks["SessionStart"][0])
            self.assertTrue((home / ".trace" / "bin" / "trace-hook").is_file())

    def test_all_host_adapters_have_global_and_project_rule_surfaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); home = base / "home"; home.mkdir(); project = base / "project"; project.mkdir()
            init_hosts(list(HOSTS), home, dry_run=False)
            for host, adapter in HOSTS.items():
                for relative in adapter["rules"]:
                    self.assertIn("trace-rule:start", (home / relative).read_text(), host)
                if host == "claude":
                    # Claude's hooks, skills and MCP ship in the Trace plugin.
                    settings = json.loads((home / ".claude/settings.json").read_text())
                    self.assertTrue(settings["enabledPlugins"]["trace@trace-local"])
                    plugin_hooks = (home / ".trace-plugins/marketplace/hooks/hooks.json").read_text()
                    self.assertNotIn("__TRACE_PYTHON__", plugin_hooks)
                    self.assertIn("enqueue.py", plugin_hooks)
                elif adapter.get("hook"):
                    self.assertTrue((home / adapter["hook_path"]).is_file(), host)
                    self.assertIn("trace-hook", (home / adapter["hook_path"]).read_text(), host)
            copilot = json.loads((home / ".copilot/hooks/trace.json").read_text())
            self.assertEqual(copilot["version"], 1)
            self.assertIn("type", copilot["hooks"]["sessionStart"][0])
            kiro = json.loads((home / ".kiro/hooks/trace.json").read_text())
            self.assertEqual(kiro["version"], "v1")
            self.assertTrue(all("trigger" in hook and "action" in hook for hook in kiro["hooks"]))
            goose = json.loads((home / ".agents/plugins/trace/hooks/hooks.json").read_text())
            self.assertEqual(goose["hooks"]["SessionStart"][0]["hooks"][0]["type"], "command")
            opencode = (home / ".config/opencode/plugins/trace.js").read_text()
            self.assertIn("ctx.event.subscribe", opencode)
            self.assertIn(sys.executable, opencode)
            _configure_project_rules(project, list(HOSTS))
            for host in HOSTS:
                for relative in __import__("trace_runtime.cli_contract", fromlist=["_project_rule_paths"])._project_rule_paths(host):
                    self.assertIn("trace-rule:start", (project / relative).read_text(), host)
            with mock.patch.dict(os.environ, {"PATH": str(Path(sys.executable).parent)}):
                doctor = _doctor_state(home, detect_hosts(home, app_root=base / "no-apps"))
            self.assertEqual(doctor["missing"], [])

    def test_purge_records_requires_yes_and_moves_records_to_trash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            record = home / ".trace" / "sessions" / "one.json"; record.parent.mkdir(parents=True); record.write_text("{}")
            refused = self._contract_command("uninstall", home, "--purge-records", "--json")
            self.assertEqual(refused.returncode, 2)
            refused_payload = json.loads(refused.stdout)
            self.assertEqual(refused_payload["contract"], "trace.cli/uninstall")
            self.assertEqual(refused_payload["status"], "error")
            self.assertEqual(refused_payload["error"]["code"], "invalid_request")
            self.assertIn("requires explicit --yes", refused_payload["error"]["message"])
            self.assertTrue(record.exists())
            fakebin = home / "test-tools"; fakebin.mkdir()
            swift = fakebin / "swift"
            swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).absolute(); h=Path(os.environ['HOME']).resolve(); assert s.resolve().is_relative_to(h)\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
            swift.chmod(0o755)
            purge = self._contract_command("uninstall", home, "--purge-records", "--yes", "--json", path=f"{fakebin}:{os.environ.get('PATH','')}")
            self.assertEqual(purge.returncode, 0, purge.stderr + purge.stdout)
            self.assertFalse(record.exists())
            self.assertTrue(any("moved to Trash" in line for line in json.loads(purge.stdout)["actions"]))

    def test_status_attributes_linked_trash_bytes_to_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            project = home / "project"; (project / ".trace" / "sessions").mkdir(parents=True)
            session = {"session_id": "session-1", "agent": "codex", "started_at": "2026-11-23T10:00:00Z",
                       "health": {"label": "steady", "passed": True, "reliability": "reliable", "score": 100,
                                  "off_count": 0, "metrics": []},
                       "tokens": {}, "stopped": [], "kept": [], "ended_at": "2026-11-23T11:00:00Z"}
            (project / ".trace" / "sessions" / "session-1.json").write_text(json.dumps(session))
            (project / ".trace" / "trash-ledger.jsonl").write_text(json.dumps({"kind": "trash_move", "session_id": "session-1", "bytes_moved_to_trash": 4321}) + "\n")
            payload = json.loads(self._contract_command("status", home, "--project", str(project), "--json").stdout)
            self.assertEqual(payload["sessions"][0]["disk_reclaimed"], 4321)
            self.assertEqual(payload["totals"]["disk_reclaimed"], 4321)
            self.assertIn("insights", payload)
            self.assertEqual(payload["insights"]["baseline"]["restored"], 1)
            self.assertEqual(payload["insights"]["recent_outcomes"][0]["trashed_bytes"], 4321)
            self.assertTrue(payload["insights"]["recent_outcomes"][0]["impact"].endswith("KB"))
            self.assertEqual(payload["sessions"][0]["trashed_bytes"], 4321)
            self.assertEqual(payload["sessions"][0]["outcome"], "restored")

    def test_project_agents_detection_and_removal_persists_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            (home / ".codex").mkdir(parents=True)
            project = home / "projects" / "demo"
            project.mkdir(parents=True)
            (project / ".git").mkdir()
            # Generic AGENTS.md with Trace rule should only attribute detected AGENTS.md hosts (codex/antigravity), not all 14.
            (project / "AGENTS.md").write_text("<!-- trace-rule:start v=2.0 -->\nTrace rule\n<!-- trace-rule:end -->\n")
            status_before = json.loads(self._contract_command("status", home, "--project", str(project), "--json").stdout)
            demo = next(p for p in status_before["projects"] if p["path"] == str(project.resolve()))
            self.assertIn("codex", demo["agents"])
            self.assertNotIn("cursor", demo["agents"])
            self.assertNotIn("kiro", demo["agents"])

            # Configuring cursor + claude saves both and installs both project rules.
            first = self._contract_command(
                "init", home, "--project", str(project), "--host", "cursor,claude",
                "--mode", "local", "--project-only", "--json",
            )
            self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
            self.assertTrue((project / ".cursor/rules/trace.mdc").is_file())
            self.assertTrue((project / ".claude/rules/trace.md").is_file())

            # Reconfiguring with only claude removes cursor's rule and updates preferences.json agents.
            second = self._contract_command(
                "init", home, "--project", str(project), "--host", "claude",
                "--mode", "local", "--project-only", "--json",
            )
            self.assertEqual(second.returncode, 0, second.stderr + second.stdout)
            cursor_rule = project / ".cursor/rules/trace.mdc"
            if cursor_rule.exists():
                self.assertNotIn("trace-rule:start", cursor_rule.read_text())
            self.assertTrue((project / ".claude/rules/trace.md").is_file())
            prefs = json.loads((project / ".trace/preferences.json").read_text())
            self.assertEqual(prefs["agents"], ["claude"])
            status_after = json.loads(self._contract_command("status", home, "--project", str(project), "--json").stdout)
            demo_after = next(p for p in status_after["projects"] if p["path"] == str(project.resolve()))
            self.assertEqual(demo_after["agents"], ["claude"])


if __name__ == "__main__":
    unittest.main()
