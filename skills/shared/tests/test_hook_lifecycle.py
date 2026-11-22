"""Lifecycle acceptance through the installed CLI and host adapters."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from shared.footprint import snapshot_scratch
from shared.hook_queue import list_pending_for_project
from shared.preferences import write_preferences
from shared.schemas import validate_memory_event
from shared.session_contract import close_record, new_session, read_session, score_session, workloads_file
from shared.session_identity import ENV_FIELDS, payload_ids
from shared.usage import host_usage
from shared.workloads import ProcessFact, list_processes, stop_session_workloads

SKILLS = Path(__file__).resolve().parents[2]
PYTHON = sys.executable


class HookLifecycleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project with spaces"
        self.project.mkdir()
        self.state = self.project / ".trace"
        self.env = {key: value for key, value in os.environ.items() if key not in (*ENV_FIELDS, "TRACE_PROJECT", "TRACE_HOST", "PLUGIN_ROOT")}
        self.env.update(HOME=str(self.home), TRACE_HOME=str(self.home / ".trace"), TRACE_HOOK_SYNC="1",
                        TRACE_FORCE_PROJECT_HOOKS="1", PYTHONDONTWRITEBYTECODE="1")
        write_preferences(self.project, mode="default", configured=True, keep_workload_kinds=["keep-preview"])

    def run_command(self, *args, data=None, env=None, check=True):
        return subprocess.run([PYTHON, *map(str, args)], input=json.dumps(data) if data is not None else "",
                              cwd=self.project, env=env or self.env, text=True, capture_output=True,
                              check=check, timeout=20)

    def start(self, host="cursor", **payload):
        return json.loads(self.run_command(SKILLS / "hooks" / "cue_context.py", "--host", host, data=payload).stdout)

    def end(self, host="cursor", *, env=None, **payload):
        return self.run_command(SKILLS / "hooks" / "enqueue.py", "--host", host, "--event", "stop", data=payload, env=env)

    def cli(self, *args, **kwargs):
        return self.run_command(SKILLS / "shared" / "scripts" / "tracectl", *args, **kwargs)

    def install(self):
        return self.run_command(SKILLS / "install_project.py", "--project", self.project,
                                "--agents", "codex,cursor,claude", "--mode", "local")

    def child(self, kind="preview"):
        proc = subprocess.Popen([PYTHON, "-c", "import time; time.sleep(90)"], cwd=self.project, env=self.env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)

        def finish():
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)

        self.addCleanup(finish)
        fact = next(row for row in list_processes() if row.pid == proc.pid)
        note = {"pid": proc.pid, "pgid": fact.pgid, "started_at": fact.started_at,
                "cwd": str(self.project), "kind": kind}
        return proc, note

    def test_installed_hooks_stop_real_workload_keep_preference_and_handle_cue(self):
        self.install()
        start_config = json.loads((self.project / ".cursor" / "hooks.json").read_text())
        end_config = start_config["hooks"]["sessionEnd"][0]["command"]
        self.assertIn("--host cursor", end_config)
        (self.state / "pending-cues.jsonl").write_text('{"event":"install","enqueued_at":"2026-01-01T00:00:00Z"}\n')
        hook = self.state / "hooks"
        shim = self.state / "bin" / "tracectl"
        context = json.loads(self.run_command(hook / "cue_context.py", "--host", "cursor",
                             data={"conversation_id": "host-conversation", "hook_event_name": "sessionStart"}).stdout)
        self.assertIn(str(shim), context["additional_context"])
        self.assertEqual(context["env"]["TRACE_SESSION_ID"], "host-conversation")
        self.assertEqual(context["env"]["PATH"].split(os.pathsep)[0], str(shim.parent))
        baseline = read_session(self.project, "host-conversation")
        self.assertFalse(baseline["late_open"])
        self.assertIn("tmp_baseline", baseline["footprint_mark"])
        self.assertIsInstance(baseline["process_baseline"], list)
        self.assertEqual(json.loads((self.state / "pending-cues.jsonl").read_text())["status"], "handled")
        owned, note = self.child()
        keep, keep_note = self.child("keep-preview")
        stranger, _ = self.child()
        # Terminal shell may supply a legacy alias. The host ID wins.
        cli_env = dict(self.env, TRACE_SESSION_ID="host-conversation")
        attempt = self.run_command(shim, "note-workload", "--session-id", "agent-alias", "--file", "-",
                                   env=cli_env, data={**note, "pgid": note["pgid"] + 1}, check=False)
        self.assertNotEqual(attempt.returncode, 0)
        self.assertFalse(workloads_file(self.project, "host-conversation").exists())
        self.assertEqual(json.loads(self.run_command(shim, "note-workload", "--session-id", "agent-alias", "--file", "-",
                                                    env=cli_env, data=[note, keep_note]).stdout)["session_id"], "host-conversation")
        self.assertFalse(workloads_file(self.project, "agent-alias").exists())
        transcript = self.state / "tmp" / "usage.jsonl"
        transcript.write_text('{"payload":{"info":{"total_token_usage":{"input_tokens":11,"output_tokens":7}}}}\n')
        begin = time.monotonic()
        self.run_command(hook / "enqueue.py", "--host", "cursor", "--event", "stop",
                         env=dict(self.env, TRACE_HOOK_SYNC="0"),
                         data={"conversation_id": "host-conversation", "hook_event_name": "sessionEnd",
                               "transcript_path": str(transcript)})
        self.assertLess(time.monotonic() - begin, 3)
        self.assertIn(owned.wait(timeout=10), (-signal.SIGTERM, -signal.SIGKILL))
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            result = read_session(self.project, "host-conversation")
            if result.get("ended_at") and not list_pending_for_project(self.project, home=self.env["TRACE_HOME"]):
                break
            time.sleep(0.05)
        self.assertIsNone(keep.poll())
        self.assertIsNone(stranger.poll())
        self.assertEqual([row["pid"] for row in result["stopped"]], [owned.pid])
        self.assertEqual([row["pid"] for row in result["kept"]], [keep.pid])
        self.assertEqual(result["tokens"], {"status": "known", "input": 11, "output": 7, "total": 18})
        self.assertIn(result["health"]["reliability"], {"partial", "reliable"})
        self.assertFalse(list_pending_for_project(self.project, home=self.env["TRACE_HOME"]))
        inbox = [json.loads(line) for line in (self.state / "pending-cues.jsonl").read_text().splitlines()]
        self.assertEqual([(row["event"], row["status"]) for row in inbox], [("install", "handled"), ("sessionEnd", "handled")])
        repeated = self.run_command(shim, "session-end", "--session-id", "host-conversation")
        self.assertEqual(json.loads(repeated.stdout)["stopped"], 1)
        self.assertEqual(read_session(self.project, "host-conversation")["stopped"], result["stopped"])

    def test_lazy_open_and_legacy_workload_without_session(self):
        result = self.cli("brief", env=dict(self.env, TRACE_SESSION_ID="headless"))
        self.assertIn("opened late", result.stderr)
        self.assertIn("headless", result.stdout)
        self.assertTrue(read_session(self.project, "headless")["late_open"])
        proc, note = self.child()
        workloads_file(self.project, "legacy").write_text(json.dumps([note]))
        self.end(conversation_id="actual", session_id="actual", thread_id="legacy", hook_event_name="sessionEnd")
        self.assertIn(proc.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        recovered = read_session(self.project, "actual")
        self.assertEqual(recovered["stopped"][0]["pid"], proc.pid)
        self.assertEqual(recovered["tokens"]["status"], "unknown")
        self.assertTrue(recovered["tokens"]["reason"])
        self.assertEqual(recovered["health"]["reliability"], "partial")
        self.assertIsNone(recovered["health"]["score"])
        self.assertIn("after work", self.cli("brief", "--session-id", "actual").stdout)

    def test_first_note_lazily_opens_and_cli_tokens_finalize(self):
        proc, note = self.child()
        env = dict(self.env, TRACE_SESSION_ID="note-first")
        result = self.cli("note-workload", "--file", "-", env=env, data=note)
        self.assertIn("opened late", result.stderr)
        self.assertTrue(read_session(self.project, "note-first")["late_open"])
        closed = json.loads(self.cli("session-end", "--tokens", "-", env=env, data={"input": 2, "output": 3}).stdout)
        self.assertEqual(closed["tokens"]["total"], 5)
        self.assertEqual(proc.wait(timeout=5), -signal.SIGTERM)

    def test_queue_dedupe_at_enqueue_and_codex_attribution(self):
        # An older Claude-configured compatibility hook can run under Codex.
        payload = {"sessionId": "c-1", "hook_event_name": "sessionEnd"}
        (self.state / "opt-out").write_text("1")
        self.end("claude", env=dict(self.env, PLUGIN_ROOT="/codex/plugin"), **payload)
        self.assertFalse((self.state / "hook-queue.jsonl").exists())
        (self.state / "opt-out").unlink()
        # No configured project lifecycle yet, so inspect duplicate enqueue directly.
        (self.state / "preferences.json").unlink()
        self.end("claude", env=dict(self.env, PLUGIN_ROOT="/codex/plugin"), **payload)
        self.end("codex", **payload)
        for path in (self.state / "hook-queue.jsonl", self.home / ".trace" / "hook-queue.jsonl"):
            entries = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["host"], "codex")
            self.assertEqual(entries[0]["event"], "sessionEnd")
            self.assertEqual(entries[0]["meta"]["hook_event_name"], "sessionEnd")

    def test_install_handoff_keeps_other_project_rows_and_marks_unscoped_in_full_pass(self):
        global_queue = self.home / ".trace" / "hook-queue.jsonl"
        global_queue.parent.mkdir()
        other = self.root / "other"
        original = [{"project": str(other), "event": event, "host": "claude", "meta": {"session_id": "same"},
                     "enqueued_at": f"2026-11-22T16:00:0{i}Z"} for i, event in enumerate(("Stop", "SessionEnd"))]
        cue = {"project": str(self.project), "event": "install", "enqueued_at": "2026-11-22T16:00:01Z"}
        global_queue.write_text("".join(json.dumps(row) + "\n" for row in [*original, cue]))
        self.install()
        self.assertEqual([json.loads(line) for line in global_queue.read_text().splitlines()], original)
        self.assertEqual(json.loads((self.state / "pending-cues.jsonl").read_text())["event"], "install")
        self.cli("full-pass")
        self.assertEqual(json.loads((self.state / "pending-cues.jsonl").read_text())["status"], "handled")

    def test_formats_kind_upsert_and_manifest_detect_source_and_install_drift(self):
        self.install()
        shim = self.state / "bin" / "tracectl"
        formats = self.run_command(shim, "formats").stdout
        example = formats.split("Complete example:\n")[1].split("\nFor revisions")[0]
        self.assertEqual(validate_memory_event(json.loads(example)[0])["event_type"], "item_instruction")
        self.assertIn("start_new_session=True", formats)
        self.assertIn(".trace/tmp", formats)
        self.assertEqual(json.loads(self.run_command(shim, "category-upsert", "--id", "preview", "--title", "Preview").stdout)["id"], "preview")
        self.assertTrue((self.state / "categories.json").is_file())
        self.assertEqual(json.loads(self.run_command(shim, "doctor", "--json").stdout)["status"], "current")
        installed_skill = self.state / "skills" / "trace" / "SKILL.md"
        installed_skill.write_text("older content")
        stale = json.loads(self.run_command(shim, "doctor", "--json", check=False).stdout)
        self.assertEqual(stale["status"], "stale")
        self.assertIn("--mode local", stale["installs"]["project"]["reinstall"])
        self.install()
        cli_file = shim.resolve()
        cli_file.write_text(cli_file.read_text() + "\n# stale version check\n")
        stale = json.loads(self.run_command(shim, "doctor", "--json", check=False).stdout)
        self.assertIn("installed CLI differs from the source CLI", stale["installs"]["project"]["reasons"])


class EvidenceTests(unittest.TestCase):
    def test_host_session_fields_and_precedence(self):
        self.assertEqual(payload_ids({"sessionId": "a", "conversation_id": "b", "thread": {"id": "c"}}), ["a", "b", "c"])
        self.assertEqual(payload_ids({"thread_id": "t"}), ["t"])

    def test_relative_and_absolute_thresholds_and_short_windows(self):
        before = {"disk_bytes": 100_000_000, "memory_bytes": 10_000_000, "cpu_percent": 80}
        after = {"disk_bytes": 100_900_000, "memory_bytes": 11_000_000, "cpu_percent": 85}
        self.assertEqual(score_session(before, after)["health"]["off_count"], 0)
        self.assertEqual(score_session({}, {"disk_bytes": 8192})["health"]["off_count"], 0)
        self.assertEqual(score_session(before, {"disk_bytes": 102_000_000, "memory_bytes": 24_000_000,
                                                "cpu_percent": 95})["health"]["off_count"], 3)
        document = new_session(session_id="s", project_id="p", project_root="/p", agent="test",
                               captured_at="2026-11-22T00:00:00Z")
        document["process_baseline"] = []
        self.assertEqual(close_record(document, metrics={}, captured_at="2026-11-22T00:00:03Z")["health"]["reliability"], "partial")
        self.assertEqual(close_record(document, metrics={}, captured_at="2026-11-22T00:01:00Z")["health"]["reliability"], "reliable")

    def test_candidate_filters_and_pgid_recheck(self):
        pid = os.getpid()
        pgid = os.getpgrp()
        stamp = "2026-11-22T00:01:00Z"
        live = [ProcessFact(1, 0, 1, stamp, "/", "/sbin/init"),
                ProcessFact(pid, 1, pgid, stamp, "/project", "helper"),
                ProcessFact(100101, pid, 100101, stamp, "/project", "probe"),
                ProcessFact(100102, 1, 100102, stamp, "", "unreadable"),
                ProcessFact(100103, 1, 100103, stamp, "/", "/usr/sbin/platform-daemon"),
                ProcessFact(100104, 1, 100104, stamp, "/other", "other"),
                ProcessFact(100105, 1, 100105, stamp, "/project", "preview")]
        owned = live[-1]
        signal_spy = []
        new_group = ProcessFact(owned.pid, 1, 100106, stamp, owned.cwd, owned.command)
        result = stop_session_workloads([owned], project_root="/project", session_started_at=stamp, baseline=[], live=live,
                                        recheck=lambda: [new_group], signal_one=lambda *v: signal_spy.append(v),
                                        signal_group=lambda *v: signal_spy.append(v))
        self.assertEqual(signal_spy, [])
        self.assertEqual([row["pid"] for row in result["candidates"]], [100104])

    def test_tmp_scratch_uses_ctime_and_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain"
            path.write_bytes(b"test")
            os.utime(path, (1, 1))
            when = (datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat()
            self.assertIn(str(path), snapshot_scratch([path.parent], session_started_at=when))
            with patch("shared.footprint.os.getuid", return_value=os.getuid() + 1):
                self.assertEqual(snapshot_scratch([path.parent], session_started_at=when), {})

    def test_usage_never_opens_credential_path_and_uses_explicit_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "auth.json"
            path.touch()
            alias = path.with_name("transcript.json")
            alias.symlink_to(path)
            with patch("shared.usage.os.open", side_effect=AssertionError("credential path opened")):
                self.assertEqual(host_usage({"transcript_path": str(alias)}, path.parent)["status"], "unknown")
            self.assertEqual(host_usage({"usage": {"inputTokens": 3, "outputTokens": 5}}, path.parent)["total"], 8)
