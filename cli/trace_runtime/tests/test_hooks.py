"""The stop hook must return promptly and never instruct the harness to keep running."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "plugins" / "trace" / "hooks" / "enqueue.py"


class HookTests(unittest.TestCase):
    def install_env(self, project: Path) -> dict[str, str]:
        env = dict(os.environ, HOME=str(project / "home"), TRACE_HOME=str(project / "trace-home"))
        if sys.platform == "darwin":
            tools = project / "test-tools"
            tools.mkdir(exist_ok=True)
            swift = tools / "swift"
            swift.write_text(f"#!{sys.executable}\nimport os,sys,uuid\nfrom pathlib import Path\ns=Path(sys.argv[2]).absolute(); h=Path(os.environ['HOME']).absolute()\nt=h/'fixture-trash'/uuid.uuid4().hex; t.mkdir(parents=True); s.rename(t/s.name); print(t/s.name)\n")
            swift.chmod(0o755)
            env["PATH"] = f"{tools}:{env.get('PATH', '')}"
        return env

    def invoke(self, project, payload=b'{}'):
        env = dict(os.environ, TRACE_HOME=str(project / "home"), TRACE_PROJECT=str(project))
        started = time.perf_counter()
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "--event", "stop"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        try:
            proc.stdin.write(payload)
            proc.stdin.flush()  # Deliberately do not close stdin.
            proc.wait(timeout=1)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout.read(), b'')  # No instruction to continue a turn.
            return time.perf_counter() - started
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdin.close()
            proc.stdout.close()
            proc.stderr.close()

    def test_open_stdin_does_not_hold_stop_hook(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            elapsed = self.invoke(project, b'{"session_id":"s","reason":"private prompt"}')
            record = json.loads((project / "home/hook-queue.jsonl").read_text())
            self.assertEqual(record["meta"], {"session_id": "s", "hook_event_name": "stop"})
            self.assertLess(elapsed, 1)

    def test_opt_out_and_unwritable_queue_do_not_hinder_harness(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            (project / ".trace/opt-out").write_text("opt-out")
            self.invoke(project)
            self.assertFalse((project / "home").exists())
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".trace").mkdir()
            (project / "home").write_text("not a directory")
            self.invoke(project)
            self.assertTrue((project / ".trace/hook-queue.jsonl").exists())

    def test_unmanaged_folder_does_not_get_trace_state(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.invoke(project)
            self.assertFalse((project / ".trace").exists())
            self.assertFalse((project / "home").exists())

    def test_plugin_copies_match_the_canonical_hook(self):
        repo = SCRIPT.parents[3]
        hooks_dir = SCRIPT.parent
        names = ("enqueue.py", "cue_context.py", "resolve_shared.py")
        for host in ("cursor", "codex", "claude", "antigravity"):
            for name in names:
                self.assertEqual(
                    (repo / "build" / "plugins" / host / "hooks" / name).read_bytes(),
                    (hooks_dir / name).read_bytes(),
                    f"{host}/hooks/{name}",
                )
        market = repo / "build" / "plugins" / "marketplaces" / "trace" / "hooks"
        for name in names:
            self.assertEqual((market / name).read_bytes(), (hooks_dir / name).read_bytes(), name)

    def test_drain_dedupes_plugin_and_project_stop_for_same_session(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "home"
            home.mkdir()
            proj = Path(directory) / "proj"
            proj.mkdir()
            (proj / ".trace").mkdir()
            (proj / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            queue = home / "hook-queue.jsonl"
            queue.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "hook",
                        "event": "Stop",
                        "host": "claude",
                        "project": str(proj),
                        "enqueued_at": "2026-01-01T00:00:00Z",
                        "meta": {"session_id": "sess-1"},
                    }
                )
                + "\n"
                + json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "hook",
                        "event": "stop",
                        "host": "plugin",
                        "project": str(proj),
                        "enqueued_at": "2026-01-01T00:00:01Z",
                        "meta": {"session_id": "sess-1"},
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            env = dict(os.environ, TRACE_HOME=str(home), TRACE_PROJECT=str(proj))
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--drain"],
                capture_output=True,
                text=True,
                env=env,
                check=True,
            )
            rows = json.loads(proc.stdout)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["meta"]["session_id"], "sess-1")
            self.assertEqual(rows[0]["host"], "claude")

    def test_drain_flag_preserves_other_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "home"
            home.mkdir()
            proj = Path(directory) / "proj"
            other = Path(directory) / "other"
            proj.mkdir()
            other.mkdir()
            (proj / ".trace").mkdir()
            (proj / ".trace" / "preferences.json").write_text(
                '{"schema_version":1,"mode":"default","configured":true,"suppressed_items":[]}\n',
                encoding="utf-8",
            )
            queue = home / "hook-queue.jsonl"
            queue.write_text(
                json.dumps({"schema_version": 1, "kind": "hook", "event": "stop", "host": "t",
                            "project": str(proj), "enqueued_at": "2026-01-01T00:00:00Z", "meta": {}})
                + "\n"
                + json.dumps({"schema_version": 1, "kind": "hook", "event": "stop", "host": "t",
                              "project": str(other), "enqueued_at": "2026-01-01T00:00:01Z", "meta": {}})
                + "\n",
                encoding="utf-8",
            )
            env = dict(os.environ, TRACE_HOME=str(home), TRACE_PROJECT=str(proj))
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--drain"],
                capture_output=True,
                text=True,
                env=env,
                check=True,
            )
            rows = json.loads(proc.stdout)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["project"], str(proj))
            remaining = queue.read_text(encoding="utf-8")
            self.assertIn(str(other), remaining)
            self.assertNotIn(str(proj), remaining)

    def test_install_project_agent_filtering(self):
        installer = REPO / "scripts" / "install_project.py"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            # Only install for cursor
            env = dict(os.environ, HOME=str(project / "home"), TRACE_FORCE_PROJECT_HOOKS="1",
                       TRACE_HOME=str(project / "trace-home"))
            subprocess.run(
                [sys.executable, str(installer), "--project", str(project), "--agents", "cursor"],
                check=True,
                env=env,
            )
            self.assertTrue((project / ".cursor" / "rules" / "trace.mdc").exists())
            hooks = json.loads((project / ".cursor" / "hooks.json").read_text(encoding="utf-8"))
            stop_cmd = hooks["hooks"]["stop"][0]["command"]
            self.assertIn("--event stop", stop_cmd)
            self.assertIn("--host cursor", stop_cmd)
            self.assertFalse((project / "AGENTS.md").exists())
            self.assertFalse((project / "CLAUDE.md").exists())

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            # Install for multiple agents: claude and codex
            env = dict(os.environ, HOME=str(project / "home"), TRACE_FORCE_PROJECT_HOOKS="1",
                       TRACE_HOME=str(project / "trace-home"))
            subprocess.run(
                [sys.executable, str(installer), "--project", str(project), "--agents", "claude,codex"],
                check=True,
                env=env,
            )
            self.assertTrue((project / "CLAUDE.md").exists())
            self.assertTrue((project / "AGENTS.md").exists())
            self.assertFalse((project / ".cursor" / "rules" / "trace.mdc").exists())
            claude = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual({"SessionStart", "Stop", "SessionEnd"}, set(claude["hooks"]))
            for event, expected in (("SessionStart", "cue_context.py"), ("Stop", "--event Stop"),
                                    ("SessionEnd", "--event SessionEnd")):
                command = claude["hooks"][event][0]["hooks"][0]["command"]
                self.assertIn(expected, command)
                self.assertIn("--host claude", command)
                self.assertIn(str(project / ".trace" / "hooks"), command)
            cmd = claude["hooks"]["Stop"][0]["hooks"][0]["command"]
            self.assertIn("--event Stop", cmd)
            self.assertIn("--host claude", cmd)
            codex_path = project / ".codex" / "hooks.json"
            codex = json.loads(codex_path.read_text(encoding="utf-8"))
            codex["hooks"]["UserPromptSubmit"] = [{"hooks": [
                {"type": "command", "command": "python3 user-codex-hook.py"}
            ]}]
            codex_path.write_text(json.dumps(codex), encoding="utf-8")
            # Reinstall is idempotent and retains unrelated user settings.
            claude["permissions"] = {"defaultMode": "acceptEdits"}
            (project / ".claude" / "settings.json").write_text(json.dumps(claude), encoding="utf-8")
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--agents", "claude",
                            "--mode", "standard"], check=True,
                           env=dict(os.environ, HOME=str(project / "home"), TRACE_HOME=str(project / "trace-home"),
                                    TRACE_FORCE_PROJECT_HOOKS="1"))
            again = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(again["permissions"], claude["permissions"])
            for event in ("SessionStart", "Stop", "SessionEnd"):
                self.assertEqual(len(again["hooks"][event]), 1)
            codex_after = json.loads(codex_path.read_text(encoding="utf-8"))
            self.assertIn("user-codex-hook.py", json.dumps(codex_after))
            self.assertNotIn(".trace/hooks", json.dumps(codex_after))

            # Disabling Claude removes its stale Trace entries but keeps its other settings/hooks.
            again["hooks"]["UserPromptSubmit"] = [{"hooks": [
                {"type": "command", "command": "python3 user-claude-hook.py"}
            ]}]
            (project / ".claude" / "settings.json").write_text(json.dumps(again), encoding="utf-8")
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--agents", "codex",
                            "--mode", "standard"], check=True,
                           env=dict(os.environ, HOME=str(project / "home"), TRACE_HOME=str(project / "trace-home"),
                                    TRACE_FORCE_PROJECT_HOOKS="1"))
            claude_after = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(claude_after["permissions"], claude["permissions"])
            self.assertIn("user-claude-hook.py", json.dumps(claude_after))
            self.assertNotIn(".trace/hooks", json.dumps(claude_after))
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--uninstall"],
                           check=True, env=self.install_env(project))
            after_uninstall = json.loads((project / ".claude" / "settings.json").read_text())
            self.assertEqual(after_uninstall["permissions"], claude["permissions"])
            self.assertIn("user-claude-hook.py", json.dumps(after_uninstall))
            self.assertNotIn(".trace/hooks", json.dumps(after_uninstall))

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--agents", "claude",
                            "--mode", "standard"], check=True,
                           env=dict(os.environ, HOME=str(project / "home"), TRACE_HOME=str(project / "trace-home"),
                                    TRACE_FORCE_PROJECT_HOOKS="1"))
            standard = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual({"SessionStart", "Stop", "SessionEnd"}, set(standard["hooks"]))

    def test_project_reconfigure_replaces_legacy_trace_hook_commands(self):
        installer = REPO / "scripts" / "install_project.py"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            cursor_hooks = project / ".cursor" / "hooks.json"
            cursor_hooks.parent.mkdir(parents=True)
            cursor_hooks.write_text(json.dumps({"version": 1, "hooks": {
                "sessionStart": [{"command": "python3 plugins/trace/hooks/cue_context.py --host cursor"}],
                "stop": [{"command": "python3 plugins/trace/hooks/enqueue.py --host cursor --event stop"}],
                "sessionEnd": [{"command": "python3 plugins/trace/hooks/enqueue.py --host cursor --event sessionEnd"}],
            }}))
            codex_hooks = project / ".codex" / "hooks.json"
            codex_hooks.parent.mkdir(parents=True)
            codex_hooks.write_text(json.dumps({"hooks": {
                "SessionStart": [{"hooks": [{"type": "command", "command":
                    'python3 "plugins/trace/hooks/cue_context.py" --host codex'}]}],
                "Stop": [{"hooks": [{"type": "command", "command":
                    'python3 "plugins/trace/hooks/enqueue.py" --host codex --event Stop'}]}],
                "SessionEnd": [{"hooks": [{"type": "command", "command":
                    'python3 "plugins/trace/hooks/enqueue.py" --host codex --event SessionEnd'}]}],
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 user-hook.py"}]}],
            }}))

            subprocess.run(
                [sys.executable, str(installer), "--project", str(project), "--agents", "cursor,codex"],
                check=True,
                env={**self.install_env(project), "TRACE_FORCE_PROJECT_HOOKS": "1"},
            )

            cursor = json.loads(cursor_hooks.read_text())["hooks"]
            for event in ("sessionStart", "stop", "sessionEnd"):
                self.assertEqual(len(cursor[event]), 1)
                self.assertIn(".trace/hooks/", cursor[event][0]["command"])
            codex = json.loads(codex_hooks.read_text())["hooks"]
            for event in ("SessionStart", "Stop", "SessionEnd"):
                commands = [hook["command"] for group in codex[event] for hook in group["hooks"]]
                self.assertEqual(len(commands), 1)
                self.assertIn(".trace/hooks/", commands[0])
            self.assertIn("user-hook.py", json.dumps(codex["UserPromptSubmit"]))

    def test_install_project_local_mode_skips_tracked_rules(self):
        installer = REPO / "scripts" / "install_project.py"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".git" / "info").mkdir(parents=True)
            (project / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
            (project / "AGENTS.md").write_text("# Existing\n", encoding="utf-8")
            (project / "CLAUDE.md").write_text("# Existing Claude\n", encoding="utf-8")
            subprocess.run(
                [
                    sys.executable,
                    str(installer),
                    "--project",
                    str(project),
                    "--agents",
                    "claude,codex,cursor",
                    "--mode",
                    "local",
                ],
                check=True,
                env=dict(os.environ, HOME=str(project / "home"), TRACE_HOME=str(project / "trace-home"),
                         TRACE_FORCE_PROJECT_HOOKS="1"),
            )
            self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), "# Existing\n")
            self.assertEqual((project / "CLAUDE.md").read_text(encoding="utf-8"), "# Existing Claude\n")
            # Local mode writes untracked rule surfaces (not tracked AGENTS.md/CLAUDE.md).
            self.assertTrue((project / "CLAUDE.local.md").is_file())
            self.assertTrue((project / "AGENTS.local.md").is_file())
            self.assertTrue((project / ".claude" / "rules" / "trace.md").is_file())
            self.assertTrue((project / ".cursor" / "rules" / "trace.mdc").is_file())
            self.assertTrue((project / ".claude" / "settings.local.json").exists())
            self.assertTrue((project / ".cursor" / "hooks.json").exists())
            self.assertTrue((project / ".codex" / "hooks.json").exists())
            exclude = (project / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn(".trace/", exclude)
            self.assertIn("CLAUDE.local.md", exclude)
            prefs = json.loads((project / ".trace" / "preferences.json").read_text(encoding="utf-8"))
            self.assertEqual(prefs["mode"], "default")
            local_claude = json.loads((project / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
            self.assertEqual({"SessionStart", "Stop", "SessionEnd"}, set(local_claude["hooks"]))
            for event in ("SessionStart", "Stop", "SessionEnd"):
                command = local_claude["hooks"][event][0]["hooks"][0]["command"]
                self.assertIn("--host claude", command)
                self.assertIn(str(project / ".trace" / "hooks"), command)
            subprocess.run([sys.executable, str(installer), "--project", str(project), "--uninstall"],
                           check=True, env=self.install_env(project))
            self.assertFalse((project / ".claude" / "settings.local.json").exists())
