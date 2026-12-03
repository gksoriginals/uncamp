"""Session records, installation manifest, and process evidence."""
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
from trace_runtime.session_lifecycle import close_session, open_session
from trace_runtime.preferences import write_preferences
from trace_runtime.core import (
    BRIEF_STDOUT_BYTES,
    COMPACT_STDOUT_BYTES,
    FORMATS_TOPIC_STDOUT_BYTES,
    SESSION_SMOKE_STDOUT_BYTES,
    validate_memory_event,
)
from trace_runtime.session import close_record, new_session, read_session, score_session, workloads_file
from trace_runtime.session import ENV_FIELDS, baseline_file, payload_ids, read_baseline, write_baseline
from trace_runtime.workloads import ProcessFact, list_processes, stop_session_workloads
from trace_runtime.usage_tracking import _sample, read_host_session

RUNTIME = Path(__file__).resolve().parents[2]
REPO = RUNTIME.parent
SKILLS = REPO / "skills"
PYTHON = sys.executable


class SessionRecordTests(unittest.TestCase):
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
        self.env.update(HOME=str(self.home), TRACE_HOME=str(self.home / ".trace"), PYTHONDONTWRITEBYTECODE="1",
                        PYTHONPATH=str(REPO / "cli"))
        write_preferences(self.project, mode="default", configured=True, keep_workload_kinds=["keep-preview"])

    def run_command(self, *args, data=None, env=None, check=True):
        return subprocess.run([PYTHON, *map(str, args)], input=json.dumps(data) if data is not None else "",
                              cwd=self.project, env=env or self.env, text=True, capture_output=True,
                              check=check, timeout=20)


    def install(self):
        return self.run_command(REPO / "scripts" / "install_project.py", "--project", self.project,
                                "--agents", "codex,cursor,claude", "--mode", "local")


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


    def test_mixed_trace_and_project_shell_output_is_excluded_from_trace_usage(self):
        mixed = []
        _sample({"command": "cat .agents/skills/trace-session-end/SKILL.md && rg -n resource docs/"},
                "Trace instructions\n" + "unrelated project output " * 500, 1, mixed)
        self.assertTrue(mixed[0]["mixed_output_excluded"])

        trace_only = []
        _sample({"command": "cat .agents/skills/trace-session-end/SKILL.md"}, "Trace instructions", 1, trace_only)
        self.assertFalse(trace_only[0]["mixed_output_excluded"])


    def test_installed_mcp_bundle_and_manifest_detect_source_and_install_drift(self):
        self.install()
        shim = self.state / "bin" / "tracectl"
        runtime = self.state / "skills" / "trace_runtime"
        self.assertTrue((runtime / "mcp_server.py").is_file())
        self.assertTrue((runtime / "mcp_config.py").is_file())
        self.assertTrue((self.state / "skills" / "trace" / "SKILL.md").is_file())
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
            with patch("trace_runtime.usage_tracking.os.open", side_effect=AssertionError("credential path opened")):
                self.assertEqual(read_host_session({"transcript_path": str(alias)}, path.parent, "codex", "session")[0]["status"], "unknown")
            self.assertEqual(read_host_session({"usage": {"inputTokens": 3, "outputTokens": 5}}, path.parent, "cursor", "session")[0]["total"], 8)
