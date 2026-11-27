"""Lifecycle acceptance through the installed CLI and host adapters."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from trace_runtime.storage import prune_trace_tmp, snapshot_scratch
from trace_runtime.hook_lifecycle import close_abandoned, close_session, finish, open_session, read_host_session
from trace_runtime.hook_queue import list_pending_for_project
from trace_runtime.preferences import write_preferences
from trace_runtime.core import (
    BRIEF_STDOUT_BYTES,
    COMPACT_STDOUT_BYTES,
    FORMATS_TOPIC_STDOUT_BYTES,
    SESSION_SMOKE_STDOUT_BYTES,
    SKILL_MAX_BYTES,
    SKILL_MAX_LINES,
    validate_memory_event,
)
from trace_runtime.session import close_record, new_session, read_session, score_session, workloads_file
from trace_runtime.session import ENV_FIELDS, baseline_file, payload_ids, read_baseline, write_baseline
from trace_runtime.workloads import ProcessFact, list_processes, stop_session_workloads
from trace_runtime.usage_tracking import _sample

RUNTIME = Path(__file__).resolve().parents[2]
REPO = RUNTIME.parent
SKILLS = REPO / "skills"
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
        return json.loads(self.run_command(REPO / "plugins" / "trace" / "hooks" / "cue_context.py", "--host", host, data=payload).stdout)

    def end(self, host="cursor", *, env=None, **payload):
        return self.run_command(REPO / "plugins" / "trace" / "hooks" / "enqueue.py", "--host", host, "--event", "stop", data=payload, env=env)

    def cli(self, *args, **kwargs):
        return self.run_command(RUNTIME / "trace_runtime" / "scripts" / "tracectl", *args, **kwargs)

    def install(self):
        return self.run_command(REPO / "scripts" / "install_project.py", "--project", self.project,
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

    def test_parent_start_claims_one_child_and_routes_end_from_parent(self):
        other = self.root / "other"
        other.mkdir()
        write_preferences(other, mode="record_only", configured=True)
        index = self.home / ".trace" / "index.json"
        index.parent.mkdir()
        index.write_text(json.dumps({"schema_version": 1, "projects": [
            {"id": project.name, "roots": [str(project)], "memory_log": str(project / ".trace" / "memory")}
            for project in (self.project, other)
        ]}))
        baseline_process, _ = self.child()
        identifier = "parent-claude-session"
        context = self.start(host="claude", session_id=identifier, cwd=str(self.root))
        self.assertIn("captured a process baseline", json.dumps(context))
        self.assertFalse((self.root / ".trace").exists())
        self.assertFalse((self.state / "sessions" / f"{identifier}.json").exists())
        later_process, _ = self.child()
        self.cli("brief", "--session-id", identifier)
        session = read_session(self.project, identifier)
        self.assertFalse(session["late_open"])
        self.assertTrue(session["deferred_project_baseline"])
        pids = {row["pid"] for row in read_baseline(self.project, session)["process_baseline"]}
        self.assertIn(baseline_process.pid, pids)
        self.assertNotIn(later_process.pid, pids)
        other_brief = json.loads(self.cli("brief", "--project-root", other, "--session-id",
                                          identifier, "--json").stdout)
        self.assertTrue(other_brief["session"]["late_open"])
        self.end(host="claude", session_id=identifier, cwd=str(self.root),
                 hook_event_name="SessionEnd")
        closed = read_session(self.project, identifier)
        self.assertTrue(closed["ended_at"])
        self.assertEqual(closed["health"]["reliability"], "partial")
        self.assertFalse(read_session(other, other_brief["session_id"]).get("ended_at"))

    def test_parent_resume_claims_deferred_baseline_after_previous_window_closed(self):
        from trace_runtime import deferred_start
        from trace_runtime.session import session_file

        index = self.home / ".trace" / "index.json"
        index.parent.mkdir()
        index.write_text(json.dumps({"schema_version": 1, "projects": [
            {"id": self.project.name, "roots": [str(self.project)],
             "memory_log": str(self.project / ".trace" / "memory")}
        ]}))
        identifier = "resumed-parent-session"
        original = "2026-01-01T00:00:00Z"
        open_session(self.project, session_id=identifier, project_id="p", captured_at=original,
                     measure_footprint=False, process_rows=[])
        close_session(self.project, session_id=identifier, ended_at="2026-01-01T00:00:10Z",
                      stop=False, measure_footprint=False, live=[])

        baseline_process, _ = self.child()
        context = self.start(host="claude", session_id=identifier, cwd=str(self.root))
        self.assertIn("captured a process baseline", json.dumps(context))
        self.assertTrue(read_session(self.project, identifier)["ended_at"])
        self.cli("brief", "--session-id", identifier)

        resumed = read_session(self.project, identifier)
        self.assertTrue(resumed["deferred_project_baseline"])
        self.assertFalse(resumed["late_open"])
        self.assertEqual(resumed["agent"], "claude")
        pids = {row["pid"] for row in read_baseline(self.project, resumed)["process_baseline"]}
        self.assertIn(baseline_process.pid, pids)
        history = session_file(self.project, identifier).with_suffix(".windows.jsonl")
        self.assertEqual(json.loads(history.read_text().splitlines()[0])["ended_at"],
                         "2026-01-01T00:00:10Z")

    def test_ended_window_reopens_late_when_host_process_changes(self):
        ident = "resumed-host-process"
        started = "2026-01-01T00:00:00Z"
        open_session(self.project, session_id=ident, project_id="p", captured_at=started,
                     host_anchor={"pid": 2_000_000_002, "pgid": 2_000_000_002,
                                  "started_at": started, "birth": 12},
                     measure_footprint=False, process_rows=[])
        close_session(self.project, session_id=ident, ended_at="2026-01-01T00:00:10Z",
                      stop=False, measure_footprint=False, live=[])

        self.cli("brief", "--session-id", ident)
        resumed = read_session(self.project, ident)
        self.assertTrue(resumed["late_open"])
        self.assertNotEqual(resumed["host_anchor"]["pid"], 2_000_000_002)

    def test_project_agent_allowlist_gates_start_end_and_parent_hooks(self):
        from trace_runtime import deferred_start
        from trace_runtime.session import session_file

        write_preferences(self.project, agents=["codex"])
        identifier = "disabled-claude-session"
        self.assertEqual(self.start(host="claude", session_id=identifier), {})
        self.end(host="claude", session_id=identifier, hook_event_name="SessionEnd")
        self.assertFalse(session_file(self.project, identifier).exists())
        self.assertFalse((self.home / ".trace" / "hook-queue.jsonl").exists())

        index = self.home / ".trace" / "index.json"
        index.parent.mkdir(exist_ok=True)
        index.write_text(json.dumps({"schema_version": 1, "projects": [
            {"id": self.project.name, "roots": [str(self.project)],
             "memory_log": str(self.project / ".trace" / "memory")}
        ]}))
        parent_identifier = "disabled-claude-parent-session"
        context = self.start(host="claude", session_id=parent_identifier, cwd=str(self.root))
        self.assertEqual(context, {})
        self.assertFalse(session_file(self.project, parent_identifier).exists())
        self.assertFalse(deferred_start.has_unclaimed(self.project, parent_identifier, "claude"))

        enabled = self.start(host="codex", session_id="enabled-codex-session")
        self.assertTrue(enabled)
        enabled_id = "enabled-codex-session"
        write_preferences(self.project, agents=[])
        self.assertEqual(finish({"project": str(self.project), "host": "codex"}), {})
        self.assertIsNone(read_session(self.project, enabled_id).get("ended_at"))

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
        self.assertNotIn("footprint_mark", baseline)
        self.assertNotIn("process_baseline", baseline)
        marks = read_baseline(self.project, baseline)
        self.assertIn("tmp_baseline", marks["footprint_mark"])
        self.assertIsInstance(marks["process_baseline"], list)
        self.assertTrue(baseline_file(self.project, "host-conversation").is_file())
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
        self.assertEqual(json.loads(self.run_command(shim, "note-workload", "--session-id", "agent-alias", "--file", "-", "--json",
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
        self.assertEqual(result["tokens"]["host"], {"source": "host transcript", "input": 11, "output": 7, "total": 18})
        self.assertIn(result["health"]["reliability"], {"partial", "reliable"})
        self.assertFalse(list_pending_for_project(self.project, home=self.env["TRACE_HOME"]))
        inbox = [json.loads(line) for line in (self.state / "pending-cues.jsonl").read_text().splitlines()]
        self.assertEqual([(row["event"], row["status"]) for row in inbox], [("install", "handled"), ("sessionEnd", "handled")])
        repeated = self.run_command(shim, "session-end", "--session-id", "host-conversation", "--json")
        self.assertEqual(len(json.loads(repeated.stdout)["stopped"]), 1)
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
        self.assertEqual(recovered["tokens"]["host"]["status"], "unknown")
        self.assertTrue(recovered["tokens"]["host"]["reason"])
        self.assertEqual(recovered["health"]["reliability"], "partial")
        self.assertIsNone(recovered["health"]["score"])
        self.assertIn("after work", self.cli("brief", "--session-id", "actual").stdout)

    def test_first_note_lazily_opens_and_cli_tokens_finalize(self):
        proc, note = self.child()
        env = dict(self.env, TRACE_SESSION_ID="note-first")
        result = self.cli("note-workload", "--file", "-", env=env, data=note)
        self.assertIn("opened late", result.stderr)
        self.assertTrue(read_session(self.project, "note-first")["late_open"])
        closed = json.loads(self.cli("session-end", "--json", "--tokens", "-", env=env, data={"input": 2, "output": 3}).stdout)
        self.assertEqual(closed["tokens"]["host"]["total"], 5)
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

    def test_stop_updates_usage_without_teardown_even_when_cue_is_duplicate(self):
        self.start(session_id="turns")
        proc, note = self.child()
        env = dict(self.env, TRACE_SESSION_ID="turns")
        self.cli("note-workload", "--file", "-", env=env, data=note)
        self.end(session_id="turns", hook_event_name="Stop")
        self.end(session_id="turns", hook_event_name="Stop", usage={"inputTokens": 25, "outputTokens": 5})
        checkpoint = read_session(self.project, "turns")
        self.assertIsNone(checkpoint["ended_at"])
        self.assertIsNone(proc.poll())
        self.assertEqual(checkpoint["tokens"]["host"]["total"], 30)
        self.assertGreater(checkpoint["tokens"]["trace"]["calls"], 0)
        inbox = self.state / "pending-cues.jsonl"
        self.assertEqual(len(inbox.read_text().splitlines()), 1)
        self.end(session_id="turns", hook_event_name="SessionEnd", usage={"totalTokens": 42})
        self.assertIn(proc.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        closed = read_session(self.project, "turns")
        self.assertEqual(closed["tokens"]["host"]["total"], 42)
        self.assertEqual([row["pid"] for row in closed["stopped"]], [proc.pid])
        self.end(session_id="turns", hook_event_name="Stop", usage={"totalTokens": 36})
        self.assertEqual(read_session(self.project, "turns")["tokens"]["host"]["total"], 42)

    def test_project_local_duplicate_upgrades_host_in_queue_and_inbox(self):
        self.install()
        hook = self.state / "hooks" / "enqueue.py"
        payload = {"session_id": "mixed", "hook_event_name": "Stop", "usage": {"totalTokens": 40}}
        self.assertEqual(self.start("codex", session_id="mixed"), {})
        local_start = json.loads(self.run_command(self.state / "hooks" / "cue_context.py", "--host", "codex",
                                                  data={"session_id": "mixed"}).stdout)
        self.assertIn("Trace session mixed", local_start["additional_context"])
        self.assertTrue(read_session(self.project, "mixed"))
        self.end("claude", **payload)
        local = {**payload, "usage": {"totalTokens": 80}}
        self.run_command(hook, "--host", "codex", "--event", "Stop", data=local)
        inbox = self.state / "pending-cues.jsonl"
        rows = [json.loads(line) for line in inbox.read_text().splitlines()]
        self.assertEqual([(row["host"], row["event"]) for row in rows], [("codex", "Stop")])
        self.assertEqual(read_session(self.project, "mixed")["agent"], "codex")
        self.assertEqual(read_session(self.project, "mixed")["tokens"]["host"]["total"], 80)
        # Test the queued copies before any worker handles the cue.
        (self.state / "preferences.json").unlink()
        payload.update(session_id="queued")
        self.end("claude", **payload)
        self.run_command(hook, "--host", "codex", "--event", "Stop", data=payload)
        for queue in (self.state / "hook-queue.jsonl", self.home / ".trace" / "hook-queue.jsonl"):
            self.assertEqual([json.loads(line)["host"] for line in queue.read_text().splitlines()], ["codex"])

    def test_workload_note_schema_exposes_session_keep_fields(self):
        from trace_runtime.contracts import NOTE_WORKLOAD_SCHEMA
        fields = NOTE_WORKLOAD_SCHEMA["properties"]
        self.assertEqual(fields["keep"]["type"], "boolean")
        self.assertEqual(fields["reason"]["type"], "string")

    def test_full_pass_late_closes_only_when_original_anchor_is_gone(self):
        started = "2026-01-01T00:00:00Z"
        with patch.dict(os.environ, self.env):
            for ident, birth in (("exited", 100), ("running", 200)):
                open_session(self.project, session_id=ident, project_id="p",
                             host_anchor={"pid": os.getpid(), "pgid": os.getpgrp(),
                                          "started_at": started, "birth": birth},
                             captured_at=started, measure_footprint=False, process_rows=[])
            current = ProcessFact(os.getpid(), 1, os.getpgrp(), started, str(self.project), "host", birth=200)
            with patch("trace_runtime.hook_lifecycle.list_processes", return_value=[current]), \
                 patch("trace_runtime.hook_lifecycle.stop_session_workloads",
                       return_value={"stopped": [], "kept": [], "candidates": [], "unresolved": []}) as stop:
                close_abandoned(self.project)
            stop.assert_called_once()
        exited = read_session(self.project, "exited")
        self.assertTrue(exited["late_close"])
        self.assertIn("without SessionEnd", exited["late_close_reason"])
        self.assertEqual(exited["close_reason"], exited["late_close_reason"])
        self.assertEqual(exited["health"]["reliability"], "partial")
        self.assertIsNone(read_session(self.project, "running")["ended_at"])

    def test_caller_session_survives_abandoned_check_and_session_end_stops_note(self):
        ident = "live-caller"
        stamp = datetime.now(timezone.utc).isoformat()
        parent = {"pid": 2_000_000_001, "pgid": 2_000_000_001,
                  "started_at": "2026-01-01T00:00:00Z", "birth": 11}
        open_session(self.project, session_id=ident, project_id="p", captured_at=stamp,
                     host_anchor={"pid": 2_000_000_002, "pgid": 2_000_000_002,
                                  "started_at": "2026-01-01T00:00:01Z", "birth": 12,
                                  "parent": parent}, measure_footprint=False, process_rows=[])
        proc, note = self.child()
        env = dict(self.env, TRACE_SESSION_ID=ident)
        self.cli("note-workload", "--file", "-", env=env, data=note)
        with patch("trace_runtime.hook_lifecycle.list_processes", return_value=[]):
            self.cli("full-pass", "--session-id", ident, env=env)
        self.assertIsNone(read_session(self.project, ident)["ended_at"])
        self.end(env=env, session_id=ident, hook_event_name="SessionEnd")
        self.assertIn(proc.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        closed = read_session(self.project, ident)
        self.assertEqual([row["pid"] for row in closed["stopped"]], [proc.pid])

    def test_host_parent_keeps_window_alive_then_late_close_fallback(self):
        ident = "host-parent"
        started = "2026-01-01T00:00:00Z"
        parent = {"pid": 120, "pgid": 10, "started_at": started, "birth": 20}
        anchor = {"pid": 121, "pgid": 121, "started_at": started, "birth": 21, "parent": parent}
        open_session(self.project, session_id=ident, project_id="p", host_anchor=anchor,
                     captured_at=started, measure_footprint=False, process_rows=[])
        alive_parent = ProcessFact(120, 1, 10, started, str(self.project), "host", birth=20)
        with patch("trace_runtime.hook_lifecycle.list_processes", return_value=[alive_parent]), \
             patch("trace_runtime.hook_lifecycle.stop_session_workloads",
                   return_value={"stopped": [], "kept": [], "candidates": [], "unresolved": []}) as stop:
            close_abandoned(self.project, cutoff="2026-01-01T00:01:00Z")
        stop.assert_not_called()
        unrelated = ProcessFact(999, 1, 999, started, "/", "unrelated", birth=99)
        with patch("trace_runtime.hook_lifecycle.list_processes", return_value=[unrelated]), \
             patch("trace_runtime.hook_lifecycle.stop_session_workloads",
                   return_value={"stopped": [], "kept": [], "candidates": [], "unresolved": []}):
            close_abandoned(self.project, cutoff="2026-01-01T00:02:00Z")
        self.assertTrue(read_session(self.project, ident)["late_close"])

    def test_per_workload_keep_is_session_only_and_normal_note_stops(self):
        ident = "one-session-keep"
        self.start(session_id=ident)
        normal, normal_note = self.child("preview")
        kept, kept_note = self.child("preview")
        kept_note.update(keep=True, reason="User asked to leave this server running")
        before = json.loads((self.state / "preferences.json").read_text())
        self.cli("note-workload", "--file", "-", env=dict(self.env, TRACE_SESSION_ID=ident),
                 data=[normal_note, kept_note])
        self.end(session_id=ident, hook_event_name="SessionEnd")
        self.assertIn(normal.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        self.assertIsNone(kept.poll())
        closed = read_session(self.project, ident)
        self.assertEqual([row["pid"] for row in closed["stopped"]], [normal.pid])
        self.assertEqual([(row["pid"], row["outcome"], row.get("reason")) for row in closed["kept"]],
                         [(kept.pid, "kept_requested", "User asked to leave this server running")])
        self.assertEqual(json.loads((self.state / "preferences.json").read_text()), before)

    def test_reopened_window_keeps_first_window_provenance(self):
        ident = "reopened-session"
        first = "2026-01-01T00:00:00Z"
        open_session(self.project, session_id=ident, project_id="p", captured_at=first,
                     host_anchor={"pid": 2_000_000_002, "pgid": 2_000_000_002,
                                  "started_at": first, "birth": 12}, measure_footprint=False,
                     process_rows=[])
        close_session(self.project, session_id=ident, ended_at="2026-01-01T00:00:10Z",
                      live=[], measure_footprint=False)
        proc, note = self.child()
        env = dict(self.env, TRACE_SESSION_ID=ident)
        self.cli("note-workload", "--file", "-", env=env, data=note)
        reopened = read_session(self.project, ident)
        self.assertEqual(reopened["provenance_started_at"], first)
        self.end(env=env, session_id=ident, hook_event_name="SessionEnd")
        self.assertIn(proc.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        self.assertEqual([row["pid"] for row in read_session(self.project, ident)["stopped"]], [proc.pid])

    def test_global_adapter_defers_only_to_this_hosts_project_hooks(self):
        from trace_runtime.hook_lifecycle import _defer_to_project_adapter
        local = self.state / "hooks"
        local.mkdir(parents=True, exist_ok=True)
        (self.project / ".claude").mkdir(exist_ok=True)
        (self.project / ".claude" / "settings.local.json").write_text(
            json.dumps({"hooks": {"SessionEnd": [{"hooks": [{"command": f"python3 {local}/enqueue.py"}]}]}}))
        global_adapter = self.home / ".trace" / "hooks" / "enqueue.py"
        self.assertTrue(_defer_to_project_adapter(self.project, global_adapter, "claude"))
        self.assertFalse(_defer_to_project_adapter(self.project, global_adapter, "codex"))
        self.assertFalse(_defer_to_project_adapter(self.project, local / "enqueue.py", "claude"))

    def test_kept_child_keeps_its_launcher_and_live_birth_may_be_unknown(self):
        from trace_runtime.workloads import plan_stops
        stamp = "Thu Jan  1 00:00:05 2026"
        launcher = ProcessFact(300, 1, 300, stamp, str(self.project), "npm run dev")
        server = ProcessFact(301, 300, 300, stamp, str(self.project), "node server.js")
        note = ProcessFact(301, 300, 300, stamp, str(self.project), "node server.js", kind="preview",
                           birth=123, keep_requested=True)
        to_stop, kept, _ = plan_stops([note], [launcher, server], project_root=str(self.project),
                                      session_started_at="2025-12-31T00:00:00Z", baseline=[],
                                      attributable=set(), host_descendants=set(), protected=set())
        self.assertEqual(sorted(row.pid for row in kept), [300, 301])
        self.assertEqual(to_stop, [])

    def test_keep_request_from_a_sandboxed_shell_keeps_only_that_owned_tree(self):
        import importlib.util
        from trace_runtime.workloads import plan_stops
        ident = "sandboxed-keep"
        started = "2026-01-01T00:00:00Z"
        open_session(self.project, session_id=ident, project_id="p",
                     host_anchor={"pid": 500, "pgid": 500, "started_at": started, "birth": None},
                     captured_at=started, measure_footprint=False, process_rows=[])
        note = self.project / "keep.json"
        note.write_text(json.dumps({"pid": 311, "keep": True, "cwd": str(self.project), "reason": "browser"}))
        spec = importlib.util.spec_from_file_location(
            "note_workload_under_test", RUNTIME / "trace_runtime" / "scripts" / "note_workload.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # This unit case invokes the helper in-process, outside the sanitized
        # subprocess used by the other CLI tests. Ignore the real host session ID.
        with patch.dict(os.environ, {key: "" for key in ENV_FIELDS}):
            with patch("trace_runtime.hook_lifecycle.list_processes", return_value=[]):
                self.assertEqual(module.main(["--project-root", str(self.project), "--session-id", ident,
                                              "--file", str(note)]), 0)
        noted = json.loads(workloads_file(self.project, ident).read_text())
        self.assertEqual([(row["pid"], row.get("unverified")) for row in noted], [(311, True)])
        stamp = "Thu Jan  1 00:00:05 2026"
        launcher = ProcessFact(310, 1, 310, stamp, str(self.project), "npm run dev")
        server = ProcessFact(311, 310, 310, stamp, str(self.project), "node server.js")
        other = ProcessFact(320, 1, 320, stamp, str(self.project), "node daemon.js")
        intent = ProcessFact(311, 0, 0, "", str(self.project), "", keep_requested=True, verified=False)
        to_stop, kept, _ = plan_stops([intent], [launcher, server, other], project_root=str(self.project),
                                      session_started_at="2025-12-31T00:00:00Z", baseline=[],
                                      attributable=set(), host_descendants=set(), protected=set())
        self.assertEqual(sorted(row.pid for row in kept), [310, 311])
        self.assertEqual([row.pid for row in to_stop], [320])

    def test_old_format_sidecar_still_closes_session(self):
        ident = "old-sidecar"
        started = "2026-01-01T00:00:00Z"
        open_session(self.project, session_id=ident, project_id="p", agent="codex",
                     captured_at=started, measure_footprint=False, process_rows=[])
        write_baseline(self.project, ident, {
            "process_baseline": [],
            "footprint_mark": {"caches": {}, "entries": {"scopes": [], "entries": {}, "unavailable": []},
                               "tmp_baseline": {"/tmp/old": 12}},
        })
        closed = close_session(self.project, session_id=ident, ended_at="2026-01-01T00:00:20Z",
                               stop=False, measure_footprint=False,
                               metrics={"processes": 0, "ports": 0, "memory_bytes": 0,
                                        "cpu_percent": 0, "disk_bytes": 0})
        self.assertEqual(closed["session_id"], ident)
        self.assertTrue(closed["ended_at"])

    def test_trace_tmp_pruning_leaves_non_trace_files_alone(self):
        directory = self.project / ".trace" / "tmp"; directory.mkdir(parents=True)
        old_full_pass = directory / "session.full-pass.json"
        old_user_file = directory / "user-notes.txt"
        log = directory / "hook-worker.log"
        old_full_pass.write_text("trace")
        old_user_file.write_text("user")
        log.write_bytes(b"x" * (300 * 1024))
        old_time = time.time() - 8 * 24 * 60 * 60
        os.utime(old_full_pass, (old_time, old_time))
        os.utime(old_user_file, (old_time, old_time))
        result = prune_trace_tmp(self.project)
        self.assertFalse(old_full_pass.exists())
        self.assertTrue(old_user_file.exists())
        self.assertTrue(log.exists())
        self.assertEqual(log.stat().st_size, 256 * 1024)
        self.assertEqual(result, {"removed": 1, "truncated": 1})

    def test_session_end_cli_defers_to_live_hook_owned_session(self):
        from trace_runtime.hook_lifecycle import hook_owned_and_live
        ident = "hook-owned"
        started = "2026-01-01T00:00:00Z"
        anchor = {"pid": 400, "pgid": 400, "started_at": started, "birth": None,
                  "parent": {"pid": 401, "pgid": 401, "started_at": started, "birth": None}}
        open_session(self.project, session_id=ident, project_id="p", host_anchor=anchor,
                     captured_at=started, measure_footprint=False, process_rows=[])
        host = ProcessFact(401, 1, 401, started, "/", "host")
        self.assertTrue(hook_owned_and_live(self.project, ident, [host]))
        self.assertFalse(hook_owned_and_live(self.project, ident, []))

    def test_host_helpers_are_not_stopped_but_their_children_can_be(self):
        stamp = "2026-01-01T00:00:00Z"
        helper = ProcessFact(130, 1, 130, stamp, str(self.project),
                             f"{Path.home()}/.codex/computer-use/Helper.app/Contents/MacOS/Helper turn-ended {{}}")
        ide = ProcessFact(131, 1, 131, stamp, str(self.project), "/Applications/Cursor.app/Contents/MacOS/Cursor Helper")
        shell = ProcessFact(132, 131, 132, stamp, str(self.project), "node server.js")
        signals = []
        result = stop_session_workloads([], project_root=str(self.project), session_started_at=stamp,
                                        baseline=[], live=[helper, ide, shell],
                                        signal_one=lambda pid, sig: signals.append(pid),
                                        signal_group=lambda pgid, sig: signals.append(pgid))
        self.assertNotIn(130, signals)
        self.assertNotIn(131, signals)
        self.assertIn(132, [row["pid"] for row in result["stopped"]] + signals)

    def test_trace_adapter_and_cli_processes_are_not_stop_candidates(self):
        stamp = "2026-01-01T00:00:00Z"
        worker = ProcessFact(120, 1, 120, stamp, str(self.project),
                             f"/usr/bin/python3 {self.state}/hooks/enqueue.py --worker packet")
        cli = ProcessFact(121, 1, 121, stamp, str(self.project),
                          f"python3 {self.state}/bin/tracectl full-pass")
        result = stop_session_workloads([], project_root=str(self.project), session_started_at=stamp,
                                        baseline=[], live=[worker, cli],
                                        signal_one=lambda *_: self.fail("Trace process was signaled"))
        self.assertEqual(result["stopped"], [])
        self.assertEqual(result["candidates"], [])

    def test_session_start_and_full_pass_recover_abandoned_windows(self):
        for entry in ("start", "full-pass"):
            ident = f"abandoned-{entry}"
            open_session(self.project, session_id=ident, project_id="p",
                         host_anchor={"pid": 2_000_000_000, "pgid": 2_000_000_000,
                                      "started_at": "2026-01-01T00:00:00Z", "birth": 999},
                         captured_at="2026-01-01T00:00:00Z", measure_footprint=False, process_rows=[])
            if entry == "start":
                self.start(session_id="new-window")
            else:
                self.cli("full-pass", "--session-id", "new-window")
            self.assertTrue(read_session(self.project, ident)["late_close"])

    def test_codex_last_cumulative_usage_from_default_transcript(self):
        identifier = "codex-fixture"
        codex = self.home / "custom-codex"
        transcript = codex / "sessions" / "2026" / "11" / "23" / f"rollout-stamp-{identifier}.jsonl"
        transcript.parent.mkdir(parents=True)
        rows = [{"type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": value, "cached_input_tokens": 2, "output_tokens": 5,
                                  "total_tokens": value + 5},
            "last_token_usage": {"input_tokens": 2, "output_tokens": 1}}}} for value in (8, 15)]
        transcript.write_text("".join(json.dumps(row) + "\n" for row in rows))
        env = dict(self.env, CODEX_HOME=str(codex))
        self.end("codex", env=env, session_id=identifier, hook_event_name="Stop")
        usage = read_session(self.project, identifier)["tokens"]["host"]
        self.assertEqual(usage, {"input": 15, "output": 5, "cached": 2, "total": 20, "source": "host transcript"})

    def test_cursor_stream_usage_and_explicit_runner_tokens(self):
        ident = "cursor-run"
        self.start(session_id=ident)
        self.end(session_id=ident, hook_event_name="sessionEnd")
        original = read_session(self.project, ident)
        self.assertEqual(original["tokens"]["host"]["status"], "unknown")
        stream = self.state / "tmp" / "cursor.jsonl"
        stream.parent.mkdir(parents=True, exist_ok=True)
        stream.write_text("\n".join(json.dumps(row) for row in (
            {"type": "result", "session_id": "another-run", "usage": {"totalTokens": 400}},
            {"type": "result", "session_id": ident, "usage": {
                "inputTokens": 200, "outputTokens": 20, "cacheReadTokens": 900}},
        )))
        status = self.cli("session-usage", "--session", ident, "--from-stream", stream,
                          env=dict(self.env, TRACE_SESSION_ID="runner")).stdout
        # Cursor reports cache reads beside input, so the host total counts them too.
        self.assertIn("Host tokens 1120", status)
        streamed = read_session(self.project, ident)
        self.assertEqual(streamed["tokens"]["host"]["cached"], 900)
        self.assertEqual(streamed["tokens"]["host"]["source"], "stream result")
        self.assertEqual(streamed["ended_at"], original["ended_at"])
        self.cli("session-usage", "--session", ident, "--tokens", "-", data={"total": 222})
        self.assertEqual(read_session(self.project, ident)["tokens"]["host"]["total"], 222)

    def test_cli_usage_without_session_id_uses_single_open_session_and_status_defaults(self):
        ident = "implicit-session"
        self.start(session_id=ident)
        brief = self.cli("brief")
        self.assertEqual(brief.returncode, 0, brief.stdout + brief.stderr)
        sidecar = self.state / "sessions" / f"{ident}.usage.jsonl"
        rows = [json.loads(line) for line in sidecar.read_text().splitlines()]
        self.assertIn("brief", [row["command"] for row in rows])
        self.assertFalse((self.state / "sessions" / "local.json").exists())
        status = self.cli("session-status", env=dict(self.env, TRACE_SESSION_ID=ident))
        self.assertIn(f"Session {ident}", status.stdout)
        data = self.cli("session-status", "--json", env=dict(self.env, TRACE_SESSION_ID=ident))
        self.assertEqual(json.loads(data.stdout)["unattributed_cli_calls"], 0)

    def test_no_session_usage_is_separate_and_status_surfaces_its_count(self):
        brief = self.cli("version")
        self.assertEqual(brief.returncode, 0, brief.stdout + brief.stderr)
        rows = [json.loads(line) for line in (self.state / "unattributed-usage.jsonl").read_text().splitlines()]
        self.assertEqual([row["command"] for row in rows], ["version"])
        no_session = self.cli("session-status", check=False)
        self.assertNotEqual(no_session.returncode, 0)
        self.assertIn("No Trace sessions exist", no_session.stderr)
        self.start(session_id="status-after-unattributed")
        result = self.cli("session-status")
        self.assertIn("Session status-after-unattributed", result.stdout)
        self.assertIn("Unattributed CLI calls 2", result.stdout)

    def test_session_status_without_id_selects_latest_ended_session(self):
        self.start(session_id="ended-status")
        ended = self.cli("session-end", "--session-id", "ended-status")
        self.assertEqual(ended.returncode, 0, ended.stdout + ended.stderr)
        status = self.cli("session-status")
        self.assertIn("Session ended-status ·", status.stdout)

    def test_small_simulated_session_with_context_rereads(self):
        identifier = "budget"
        # A representative nested home tree exercises the deep footprint mark.
        for index in range(160):
            leaf = self.home / f"workspace-{index:03d}" / "nested" / "cache"
            leaf.mkdir(parents=True)
            for entry in range(8):
                (leaf / f"artifact-{entry:02d}.bin").write_bytes(b"x" * 256)
        env = dict(self.env, TRACE_SESSION_ID=identifier)
        started = self.run_command(REPO / "plugins" / "trace" / "hooks" / "cue_context.py", "--host", "codex",
                                   data={"session_id": identifier}, env=env)
        start_payload = json.loads(started.stdout)
        start_context = json.dumps(start_payload)
        self.assertIn("note-workload", start_context)
        self.assertFalse(start_context.rstrip().endswith("?"))
        proc, note = self.child()
        commands = [
            ("brief", self.cli("brief", env=env)),
            ("note-workload", self.cli("note-workload", "--file", "-", data=note, env=env)),
            ("full-pass", self.cli("full-pass", env=env)),
            ("session-status", self.cli("session-status", env=env)),
        ]
        transcript = self.state / "tmp" / "budget.jsonl"
        trace_skill = SKILLS / "trace-session-end" / "SKILL.md"
        fixture = [(f"cat {trace_skill}", trace_skill.read_text())]
        fixture.extend((f".trace/bin/tracectl {name}", run.stdout + run.stderr) for name, run in commands)
        fixture.extend(("pwd", str(self.project)) for _ in range(20))
        transcript.write_text("".join(json.dumps({
            "type": "item.completed",
            "item": {"type": "command_execution", "command": command, "aggregated_output": output},
        }) + "\n" for command, output in fixture))
        ended = self.end("codex", env=env, session_id=identifier, hook_event_name="SessionEnd",
                         transcript_path=str(transcript))
        self.assertIn(proc.wait(timeout=5), (-signal.SIGTERM, -signal.SIGKILL))
        document = read_session(self.project, identifier)
        self.assertTrue(document["ended_at"])
        self.assertEqual(document["stopped"][0]["pid"], proc.pid)
        measured = document["tokens"]["trace"]
        sidecar = self.state / "sessions" / "budget.usage.jsonl"
        receipts = {row["command"]: row for row in map(json.loads, sidecar.read_text().splitlines())}
        for name, result in commands:
            self.assertEqual(receipts[name]["stdout_bytes"], len(result.stdout.encode()))
            self.assertEqual(receipts[name]["stderr_bytes"], len(result.stderr.encode()))
        self.assertEqual(len(dict(commands)["session-status"].stdout.splitlines()), 1)
        self.assertIn("Host tokens unknown", dict(commands)["session-status"].stdout)
        self.assertLessEqual(receipts["brief"]["stdout_bytes"], BRIEF_STDOUT_BYTES)
        self.assertLessEqual(len(dict(commands)["brief"].stdout.splitlines()), 5)
        for name in ("note-workload", "full-pass", "session-status"):
            self.assertLessEqual(receipts[name]["stdout_bytes"], COMPACT_STDOUT_BYTES)
        size = sum(len(run.stdout.encode()) for _, run in commands) + len(started.stdout.encode()) + len(ended.stdout.encode())
        self.assertLessEqual(size, SESSION_SMOKE_STDOUT_BYTES)
        self.assertEqual(measured["method"], "transcript+cli_bytes/4")
        self.assertGreater(measured["context_estimate"], measured["direct_estimate"] * 10)
        self.assertGreater(measured["context_estimate"], measured["direct_estimate"])
        baseline_path = self.state / "state" / "budget.baseline.z"
        session_path = self.state / "sessions" / "budget.json"
        sidecar_size = baseline_path.stat().st_size
        session_size = session_path.stat().st_size
        expanded_baseline_size = len(zlib.decompress(baseline_path.read_bytes()))
        legacy_session = {key: value for key, value in document.items()
                          if key not in {"process_baseline", "footprint_mark"}}
        expanded_session_size = len((json.dumps(legacy_session, indent=2, ensure_ascii=False) + "\n").encode())
        self.assertLessEqual(sidecar_size, 50_000)
        self.assertLessEqual(session_size, 6_000)
        # Budget evidence for maintainers running the fixture.
        print(f"Trace exposure fixture: {size} stdout bytes, {measured['direct_estimate']} direct tokens, "
              f"{measured['context_estimate']} context tokens over {measured['calls']} attributed outputs; "
              f"session {expanded_session_size}->{session_size} B, sidecar {expanded_baseline_size}->{sidecar_size} B")

    def test_mixed_trace_and_project_shell_output_is_excluded_from_trace_usage(self):
        mixed = []
        _sample({"command": "cat .agents/skills/trace-session-end/SKILL.md && rg -n resource docs/"},
                "Trace instructions\n" + "unrelated project output " * 500, 1, mixed)
        self.assertTrue(mixed[0]["mixed_output_excluded"])

        trace_only = []
        _sample({"command": "cat .agents/skills/trace-session-end/SKILL.md"}, "Trace instructions", 1, trace_only)
        self.assertFalse(trace_only[0]["mixed_output_excluded"])

    def test_cursor_sized_lean_session_stays_within_budget(self):
        """A long Cursor session (30 model turns) that records one workload, from Cursor's own transcript shape."""
        from trace_runtime.core import WAKE_CONTEXT_BYTES
        identifier = "cursor-budget"
        env = dict(self.env, TRACE_SESSION_ID=identifier)
        started = self.run_command(REPO / "plugins" / "trace" / "hooks" / "cue_context.py", "--host", "cursor",
                                   data={"conversation_id": identifier, "workspace_roots": [str(self.project)]}, env=env)
        context = json.loads(started.stdout)["additional_context"]
        self.assertLessEqual(len(context.encode()), WAKE_CONTEXT_BYTES)
        for banned in ("--help", "doctor", "status", "formats", "brief", "inventory"):
            self.assertNotIn(banned, context)
        proc, note = self.child()
        # Lean start: the agent's only Trace call is one note for what it started, then 29 turns of coding.
        outputs = [self.cli("note-workload", "--file", "-", data={"pid": note["pid"], "kind": "dev-server"}, env=env)]
        turns = [[".trace/bin/tracectl note-workload --file -"]] + [["npm test"] for _ in range(29)]
        transcript = Path(self.home) / ".cursor" / "projects" / "p" / "agent-transcripts" / identifier / f"{identifier}.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text("".join(json.dumps({"role": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Shell", "input": {"command": command}} for command in commands]}}) + "\n"
            for commands in turns))
        self.end("cursor", env=env, conversation_id=identifier, hook_event_name="sessionEnd")
        proc.wait(timeout=5)
        measured = read_session(self.project, identifier)["tokens"]["trace"]
        self.assertEqual(measured["method"], "transcript+cli_bytes/4")
        direct_bytes = sum(len((run.stdout + run.stderr).encode()) for run in outputs) + len(context.encode())
        self.assertLessEqual(direct_bytes, 1024)
        self.assertGreater(measured["context_estimate"], measured["direct_estimate"] * 10)
        print(f"Cursor-sized exposure fixture: wake {len(context.encode())} B, {direct_bytes} direct bytes, "
              f"{measured['context_estimate']} context tokens over {len(turns)} turns")

    def test_formats_and_skills_have_bounded_entry_points(self):
        for topic in (None, "session", "workload", "memory", "cleanup", "items"):
            with self.subTest(topic=topic):
                args = ["formats"] + ([topic] if topic else [])
                self.assertLessEqual(len(self.cli(*args).stdout.encode()), FORMATS_TOPIC_STDOUT_BYTES)
        # The host that opened this window has exited, so session-end does the closing itself.
        open_session(self.project, session_id="compact", project_id=self.project.name,
                     captured_at=datetime.now(timezone.utc).isoformat(),
                     host_anchor={"pid": 2_000_000_003, "pgid": 2_000_000_003,
                                  "started_at": "2026-01-01T00:00:00Z", "birth": 13})
        end = self.cli("session-end", "--session-id", "compact")
        self.assertLessEqual(len(end.stdout.encode()), COMPACT_STDOUT_BYTES)
        self.assertIn("changed with unknown start", end.stdout)
        for skill in SKILLS.glob("*/SKILL.md"):
            with self.subTest(skill=skill.parent.name):
                self.assertLessEqual(skill.stat().st_size, SKILL_MAX_BYTES)
                self.assertLessEqual(len(skill.read_text().splitlines()), SKILL_MAX_LINES)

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
        formats = self.run_command(shim, "formats", "memory").stdout
        example = formats.split("Complete example:\n")[1].split("\nFor revisions")[0]
        self.assertEqual(validate_memory_event(json.loads(example)[0])["event_type"], "item_instruction")
        workload = self.run_command(shim, "formats", "workload").stdout
        self.assertIn("Only pid is required", workload)
        self.assertNotIn("start_new_session", workload)  # Trace does not teach shell detaching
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
        self.assertEqual(result["candidates"], [])

    def test_tmp_scratch_uses_ctime_and_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain"
            path.write_bytes(b"test")
            os.utime(path, (1, 1))
            when = (datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat()
            self.assertIn(str(path), snapshot_scratch([path.parent], session_started_at=when))
            with patch("trace_runtime.storage.os.getuid", return_value=os.getuid() + 1):
                self.assertEqual(snapshot_scratch([path.parent], session_started_at=when), {})

    def test_usage_never_opens_credential_path_and_uses_explicit_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "auth.json"
            path.touch()
            alias = path.with_name("transcript.json")
            alias.symlink_to(path)
            with patch("trace_runtime.hook_lifecycle.os.open", side_effect=AssertionError("credential path opened")):
                self.assertEqual(read_host_session({"transcript_path": str(alias)}, path.parent, "codex", "session")[0]["status"], "unknown")
            self.assertEqual(read_host_session({"usage": {"inputTokens": 3, "outputTokens": 5}}, path.parent, "cursor", "session")[0]["total"], 8)
