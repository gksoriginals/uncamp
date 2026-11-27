"""Contract checks for session baseline, stop policy, hooks, and locks.

These cover the approved idle-baseline behavior. Storage graders and fixtures
are not modified here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from trace_runtime.storage import (
    cache_paths_from_json,
    diff_footprint,
    footprint_mark,
    changed_footprint,
    footprint_report,
    is_ephemeral_root,
    measurement_cache_roots,
    snapshot_scratch,
    snapshot_tmp_baseline,
)
from trace_runtime.hook_lifecycle import close_session, open_session
from trace_runtime.hook_queue import append_record, drain_hooks
from trace_runtime.project_root import load_index, upsert_project
from trace_runtime.core import SchemaError, validate_memory_event
from trace_runtime.session import score_session
from trace_runtime.workloads import ProcessFact, plan_stops, stop_session_workloads

INSTALLER = REPO / "scripts" / "install_project.py"
CLI = ROOT / "trace_runtime" / "scripts" / "tracectl"
RECORD = REPO / "cli" / "trace_runtime" / "scripts" / "record.py"


def _fact(pid, ppid, pgid, command, cwd, started="t0", kind="process"):
    return ProcessFact(pid, ppid, pgid, started, cwd, command, kind)


class HealthScoreTests(unittest.TestCase):
    def test_back_to_baseline_and_off_count(self):
        baseline = {"processes": 0, "ports": 0,
                    "memory_bytes": 0, "cpu_percent": 0, "disk_bytes": 10}
        same = score_session(baseline, baseline, tokens={"trace": 12, "session": 40})
        self.assertTrue(same["health"]["passed"])
        self.assertEqual(same["health"]["label"], "Back to baseline")
        self.assertEqual(same["health"]["score"], 100)
        self.assertEqual(same["tokens"]["host"]["total"], 40)
        self.assertEqual(same["tokens"]["trace"]["direct_estimate"], 0)
        later = dict(baseline)
        later["processes"] = 2
        later["disk_bytes"] = 128 * 1024
        scored = score_session(baseline, later, leftover_detail="vite")
        self.assertFalse(scored["health"]["passed"])
        self.assertEqual(scored["health"]["off_count"], 2)
        self.assertEqual(scored["health"]["label"], "2 off")
        self.assertTrue(scored["dimensions"]["workloads"]["off"])
        self.assertTrue(scored["dimensions"]["storage"]["off"])
        self.assertFalse(scored["dimensions"]["health"]["off"])

    def test_session_file_round_trip_uses_the_shared_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            open_session(
                root, session_id="s-1", project_id="p", agent="cursor",
                metrics={"processes": 0, "disk_bytes": 5}, measure_footprint=False,
            )
            closed = close_session(
                root, session_id="s-1", metrics={"processes": 0, "disk_bytes": 5},
                tokens={"trace": 3, "session": 9}, stop=False, measure_footprint=False,
            )
            self.assertEqual(closed["health"]["label"], "Partial baseline")
            self.assertIsNone(closed["health"]["score"])
            self.assertEqual(closed["tokens"]["host"]["total"], 9)
            raw = json.loads((root / ".trace" / "sessions" / "s-1.json").read_text())
            self.assertEqual(raw["schema_version"], 1)
            self.assertIn("dimensions", raw)


class StopPolicyTests(unittest.TestCase):
    def test_tree_group_and_detached_daemon_keep_and_stranger(self):
        project = "/work/app"
        parent = _fact(10, 1, 10, "python parent", project)
        child = _fact(11, 10, 10, "python worker", project)
        daemon = _fact(12, 1, 99, "/usr/bin/custom-worker --service", project)
        keep = _fact(13, 1, 13, "python helper", project)
        stranger = _fact(14, 1, 14, "unrelated editor", "/other")
        # Same start time and a tool-like command, but present at session start.
        already = _fact(15, 1, 15, "/usr/bin/esbuild --service", project)
        live = [parent, child, daemon, keep, stranger, already]
        signals = []
        result = stop_session_workloads(
            [parent],
            project_root=project,
            session_started_at="t0",
            keep_pids={13},
            baseline=[already],
            live=live,
            signal_one=lambda pid, sig: signals.append(("one", pid, sig)),
            signal_group=lambda pgid, sig: signals.append(("group", pgid, sig)),
        )
        stopped = {row["pid"] for row in result["stopped"]}
        kept = {row["pid"] for row in result["kept"]}
        candidates = {row["pid"] for row in result["candidates"]}
        self.assertEqual(stopped, {10, 11, 12})
        self.assertEqual(kept, {13})
        self.assertNotIn(14, stopped)
        self.assertNotIn(14, kept)
        self.assertNotIn(15, stopped)
        self.assertNotIn(15, kept)
        self.assertEqual(candidates, set())
        self.assertIn(("group", 10, 15), signals)
        self.assertTrue(any(item[0] == "one" and item[1] == 12 for item in signals))
        self.assertFalse(any(item[1] in {14, 15} for item in signals if item[0] == "one"))

    def test_host_tree_reparented_daemon_and_language_server_provenance(self):
        project = "/work/app"
        stamp, start = "2026-11-22T00:01:00Z", "2026-11-22T00:00:00Z"
        ancestor = _fact(811000, 1, 811000, "outer shell", project, stamp)
        anchor = _fact(811001, ancestor.pid, 811001, "harness", project, stamp)
        parent = _fact(811002, anchor.pid, anchor.pgid, "npm fixture", project, stamp)
        child = _fact(811003, parent.pid, 811003, "nx fixture", project, stamp)
        grandchild = _fact(811004, child.pid, child.pgid, "vite fixture", "/external", stamp)
        daemon = _fact(811005, 1, 811005, "daemon fixture", project, stamp)
        language_server = _fact(811006, anchor.pid, 811006, "language server fixture", "", stamp)
        noise = _fact(811007, ancestor.pid, 811007, "other shell helper", "/unrelated", stamp)
        live = [ancestor, anchor, parent, child, grandchild, daemon, language_server, noise]
        signals = []
        result = stop_session_workloads(
            [], project_root=project, session_started_at=start, baseline=[], live=live, require_host_link=True,
            host_anchor={"pid": anchor.pid, "pgid": anchor.pgid, "started_at": stamp},
            signal_one=lambda pid, sig: signals.append(pid), signal_group=lambda pgid, sig: signals.append(pgid),
        )
        self.assertEqual({row["pid"] for row in result["stopped"]},
                         {parent.pid, child.pid, grandchild.pid, daemon.pid})
        self.assertEqual([row["pid"] for row in result["candidates"]], [language_server.pid])
        self.assertIn("Descends from the session host", result["candidates"][0]["evidence"])
        self.assertFalse({ancestor.pid, anchor.pid, noise.pid, language_server.pid} & set(signals))
        blocked = stop_session_workloads(
            [], project_root=project, session_started_at=start, baseline=[], live=live,
            require_host_link=True, allow_detached=False,
            host_anchor={"pid": anchor.pid, "pgid": anchor.pgid, "started_at": stamp},
            signal_one=lambda *args: None, signal_group=lambda *args: None,
        )
        self.assertIn(daemon.pid, {row["pid"] for row in blocked["candidates"]})

    def test_reused_pid_is_not_signaled(self):
        project = "/work/app"
        expected = _fact(10, 1, 10, "serve", project, started="t0")
        # Same pid, older start: this is not the noted process, and it is not
        # new to the session, so provenance does not claim it either.
        reused = _fact(10, 1, 10, "serve", project, started="s0")
        to_stop, kept, candidates = plan_stops(
            [expected], [reused], project_root=project, session_started_at="t0", baseline=[],
        )
        self.assertEqual(to_stop, [])
        self.assertEqual(kept, [])
        self.assertEqual(candidates, [])
        # A pid reused by a process that started during the session, under the
        # project, and absent from the baseline is owned by provenance.
        later = _fact(10, 1, 10, "serve", project, started="t1")
        to_stop, kept, candidates = plan_stops(
            [expected], [later], project_root=project, session_started_at="t0", baseline=[],
        )
        self.assertEqual([row.pid for row in to_stop], [10])
        self.assertEqual(kept, [])
        self.assertEqual(candidates, [])

    def test_real_process_group_and_detached_daemon(self):
        from datetime import datetime, timezone

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "app"
            other = Path(tmp) / "other"
            project.mkdir()
            other.mkdir()
            session_started_at = datetime.now(timezone.utc).replace(microsecond=0).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            already = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)  # esbuild"],
                cwd=project, start_new_session=True,
            )
            parent = subprocess.Popen(
                [sys.executable, "-c",
                 "import sys,time,subprocess; "
                 "subprocess.Popen([sys.executable,'-c','import time; time.sleep(40)']); "
                 "time.sleep(40)"],
                cwd=project, start_new_session=True,
            )
            detached = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)"],
                cwd=project, start_new_session=True,
            )
            keep = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)"],
                cwd=project, start_new_session=True,
            )
            stranger = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)"],
                cwd=other, start_new_session=True,
            )
            spawned = [already, parent, detached, keep, stranger]
            try:
                time.sleep(0.4)
                from trace_runtime.workloads import hydrate_cwd, list_processes
                table = list_processes()
                child = next((row for row in table if row.ppid == parent.pid), None)
                self.assertIsNotNone(child, "child in the process group was not visible")
                wanted = {already.pid, parent.pid, child.pid, detached.pid, keep.pid, stranger.pid}
                table = hydrate_cwd(table, wanted)
                by_pid = {row.pid: row for row in table}
                owned = by_pid[parent.pid]
                # The production end helper is separate from the workload launcher.
                # Run that boundary here so its own descendant filter remains active.
                from dataclasses import asdict

                worker = """
import json, sys
from trace_runtime.workloads import ProcessFact, stop_session_workloads
config = json.load(sys.stdin)
config['owned'] = [ProcessFact(**row) for row in config['owned']]
config['baseline'] = [ProcessFact(**row) for row in config['baseline']]
config['keep_pids'] = set(config['keep_pids'])
print(json.dumps(stop_session_workloads(**config)))
"""
                config = {"owned": [asdict(owned)], "project_root": str(project),
                          "session_started_at": session_started_at, "keep_pids": [keep.pid],
                          "baseline": [asdict(by_pid[already.pid])]}
                finished = subprocess.run([sys.executable, "-c", worker], input=json.dumps(config),
                                          env=dict(os.environ, PYTHONPATH=str(ROOT)), text=True,
                                          capture_output=True, check=True, timeout=10)
                result = json.loads(finished.stdout)
                deadline = time.time() + 3
                while time.time() < deadline and any(
                    proc.poll() is None for proc in (parent, detached)
                ):
                    time.sleep(0.05)
                self.assertIsNotNone(parent.poll(), "session parent still running")
                still = {row.pid for row in list_processes() if not row.state.startswith("Z")}
                self.assertNotIn(parent.pid, still)
                self.assertNotIn(child.pid, still)
                self.assertNotIn(detached.pid, still)
                self.assertIn(already.pid, still)
                self.assertIn(keep.pid, still)
                self.assertIn(stranger.pid, still)
                self.assertIn(detached.pid, {row["pid"] for row in result["stopped"]})
                self.assertIn(keep.pid, {row["pid"] for row in result["kept"]})
                self.assertNotIn(already.pid, {row["pid"] for row in result["stopped"]})
                self.assertNotIn(stranger.pid, {row["pid"] for row in result["candidates"]})
            finally:
                for proc in spawned:
                    if proc.poll() is None:
                        proc.kill()
                for proc in spawned:
                    proc.wait(timeout=2)


    def test_old_named_process_is_not_owned_and_unlinked_process_is_excluded(self):
        project = "/work/app"
        old = _fact(30, 1, 30, "esbuild --service", project, started="Wed Jan  1 00:00:00 2020")
        started = datetime(2026, 11, 27, 0, 0, 0).strftime("%a %b %d %H:%M:%S %Y")
        fresh = _fact(31, 1, 31, "custom-worker", project, started=started)
        outside = _fact(32, 1, 32, "custom-worker", "/somewhere", started=started)
        to_stop, kept, candidates = plan_stops(
            [],
            [old, fresh, outside],
            project_root=project,
            session_started_at="2026-11-22T00:00:00Z",
            baseline=[],
        )
        self.assertEqual([row.pid for row in to_stop], [31])
        self.assertEqual(kept, [])
        self.assertEqual(candidates, [])

    def test_keep_kind_still_applies_to_provenance(self):
        project = "/work/app"
        daemon = _fact(12, 1, 99, "custom-worker", project, started="t0", kind="dev-server")
        to_stop, kept, candidates = plan_stops(
            [],
            [daemon],
            project_root=project,
            session_started_at="t0",
            baseline=[],
            keep_kinds={"dev-server"},
        )
        self.assertEqual(to_stop, [])
        self.assertEqual([row.pid for row in kept], [12])
        self.assertEqual(candidates, [])


class HookInstallTests(unittest.TestCase):
    def test_fresh_project_hook_imports_and_enqueues(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            env = dict(os.environ, TRACE_FORCE_PROJECT_HOOKS="1", TRACE_HOME=str(project / "trace-home"))
            subprocess.run(
                [sys.executable, str(INSTALLER), "--project", str(project), "--agents", "cursor"],
                check=True, env=env, cwd=tmp,
            )
            self.assertTrue((project / ".trace" / "hooks" / "resolve_shared.py").is_file())
            hooks = json.loads((project / ".cursor" / "hooks.json").read_text())
            events = hooks["hooks"]
            self.assertIn("sessionStart", events)
            self.assertIn("sessionEnd", events)
            self.assertIn("--event sessionEnd", events["sessionEnd"][0]["command"])
            (project / ".trace").mkdir(exist_ok=True)
            from trace_runtime.session import ENV_FIELDS
            hook_env = {key: value for key, value in os.environ.items() if key not in ENV_FIELDS}
            run = subprocess.run(
                [sys.executable, str(project / ".trace" / "hooks" / "enqueue.py"), "--event", "sessionEnd"],
                input=b'{"hook_event_name":"sessionEnd"}',
                capture_output=True,
                env=dict(hook_env, TRACE_HOME=str(project / "home"), TRACE_PROJECT=str(project)),
                timeout=3,
            )
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertNotIn(b"ModuleNotFoundError", run.stderr)
            queued = (project / "home" / "hook-queue.jsonl").read_text()
            self.assertIn("sessionEnd", queued)

    def test_reinstall_repairs_enqueue_only_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            broken = project / ".trace" / "hooks"
            broken.mkdir(parents=True)
            (broken / "enqueue.py").write_text("from resolve_shared import load_trace_runtime\n", encoding="utf-8")
            env = dict(os.environ, TRACE_FORCE_PROJECT_HOOKS="1", TRACE_HOME=str(project / "trace-home"))
            subprocess.run(
                [sys.executable, str(INSTALLER), "--project", str(project), "--agents", "cursor"],
                check=True, env=env,
            )
            text = (broken / "enqueue.py").read_text(encoding="utf-8")
            self.assertIn("from trace_runtime.hook_lifecycle import", text)
            self.assertTrue((broken / "resolve_shared.py").is_file())


class ConcurrencyTests(unittest.TestCase):
    def test_enqueue_during_drain_keeps_every_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            project = Path(tmp) / "proj"
            other = Path(tmp) / "other"
            home.mkdir()
            project.mkdir()
            (project / ".trace").mkdir()
            queue = home / "hook-queue.jsonl"
            errors = []
            barrier = threading.Barrier(6)

            def append_other(worker, n):
                try:
                    barrier.wait(timeout=2)
                    for i in range(n):
                        append_record(queue, {
                            "schema_version": 1, "kind": "hook", "event": "stop",
                            "project": str(other), "enqueued_at": f"o-{worker}-{i}", "meta": {},
                        })
                except Exception as exc:
                    errors.append(exc)

            def drain():
                try:
                    barrier.wait(timeout=2)
                    for _ in range(8):
                        drain_hooks(project, home=home)
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=append_other, args=(worker, 30)) for worker in range(4)]
            threads += [threading.Thread(target=drain) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(errors, errors)
            remaining = []
            if queue.is_file():
                for line in queue.read_text().splitlines():
                    if line.strip():
                        remaining.append(json.loads(line))
            self.assertEqual(len(remaining), 120)
            self.assertTrue(all(row["project"] == str(other) for row in remaining))

    def test_index_upserts_do_not_drop_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index.md"
            mem = Path(tmp) / "memory"
            mem.mkdir()
            errors = []
            barrier = threading.Barrier(2)

            def write(project_id):
                try:
                    barrier.wait(timeout=2)
                    for _ in range(20):
                        upsert_project(
                            index, project_id=project_id, memory_log=mem,
                            roots=[str(Path(tmp) / project_id)],
                        )
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=write, args=(name,)) for name in ("alpha", "beta")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(errors, errors)
            ids = {row["id"] for row in load_index(index)["projects"]}
            self.assertEqual(ids, {"alpha", "beta"})


class IndexAndRecordTests(unittest.TestCase):
    def test_ephemeral_roots_skip_the_user_index(self):
        self.assertTrue(is_ephemeral_root("/tmp/clone"))
        self.assertTrue(is_ephemeral_root("/private/tmp/clone"))
        self.assertTrue(is_ephemeral_root("/var/folders/xx/clone"))
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "trace-home"
            home.mkdir()
            previous = os.environ.get("TRACE_HOME")
            os.environ["TRACE_HOME"] = str(home)
            try:
                index = home / "index.md"
                mem = Path(tmp) / "memory"
                mem.mkdir()
                upsert_project(index, project_id="throwaway", memory_log=mem, roots=["/tmp/trace-clone"])
                self.assertFalse(index.is_file())
                upsert_project(index, project_id="real", memory_log=mem, roots=["/Users/example/real"])
                ids = [row["id"] for row in load_index(index)["projects"]]
                self.assertEqual(ids, ["real"])
            finally:
                if previous is None:
                    os.environ.pop("TRACE_HOME", None)
                else:
                    os.environ["TRACE_HOME"] = previous

    def test_record_reads_a_file_and_does_not_run_backticks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events = root / "events.json"
            marker = root / "should-not-exist"
            events.write_text(json.dumps([{
                "schema_version": 1,
                "event_id": "e1",
                "event_type": "artifact",
                "what": {"id": "a", "kind": "build", "location": str(root / "out"), "bytes": 1, "completeness": "known"},
                "why": "note `touch " + str(marker) + "`",
                "claim": "observed",
                "agent": {"harness": "cursor", "session_id": "s"},
                "project": {"id": "p"},
                "created": {"at": "2026-11-22T00:00:00Z", "source": "observed"},
                "can_go_when": "later",
                "evidence_ids": ["e"],
                "correction_of": None,
            }]), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(RECORD), "--project-root", str(root), "--project-id", "p",
                 "--events", str(events), "--index", str(root / "index.md")],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse(marker.exists())
            refused = subprocess.run(
                [sys.executable, str(RECORD), "--project-root", str(root), "--project-id", "p",
                 "--events", "`touch should-not-run`", "--index", str(root / "index.md")],
                capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)

    def test_new_workload_outcomes_and_open_readings(self):
        event = {
            "schema_version": 1, "event_id": "c1", "event_type": "cleanup_outcome",
            "what": {
                "id": "dev", "kind": "process", "location": "runtime://process/9", "bytes": None,
                "runtime_identity": {"kind": "process", "id": "9", "started_at": "t0", "executable": "/bin/nx"},
            },
            "why": "Stopped because the session ended and this process was session-owned.",
            "claim": "observed",
            "agent": {"harness": "cursor", "session_id": "s"},
            "project": {"id": "p"},
            "created": {"at": "2026-11-22T00:00:00Z", "source": "observed"},
            "can_go_when": "Restart with the project dev task.",
            "evidence_ids": ["ps"],
            "correction_of": None,
            "cleanup": {
                "outcome": "stopped_default", "operation_id": "op-1",
                "runtime_identity": {"kind": "process", "id": "9", "started_at": "t0", "executable": "/bin/nx"},
            },
        }
        validate_memory_event(event)
        # Runtime identity is extensible: project-specific resources need no
        # Trace built-in kind or action adapter. Their native lifecycle stays
        # in the harness; Trace validates and records the evidence generically.
        project_resource = {
            "schema_version": 1, "event_id": "c2", "event_type": "cleanup_outcome",
            "what": {
                "id": "project-resource-7", "kind": "resource",
                "location": "runtime://resource/opaque-7",
                "runtime_identity": {"kind": "resource", "id": "opaque-7"},
            },
            "action": "Stopped",
            "why": "The session created this exact resource and its documented stop was verified.",
            "claim": "verified", "agent": {"harness": "codex", "session_id": "s"},
            "project": {"id": "p"},
            "created": {"at": "2026-11-22T00:00:00Z", "source": "observed"},
            "can_go_when": "Recreate with the documented project start command.",
            "evidence_ids": ["native-status"], "correction_of": None,
            "cleanup": {
                "outcome": "stopped_default", "operation_id": "op-2",
                "runtime_identity": {"kind": "resource", "id": "opaque-7"},
            },
        }
        validate_memory_event(project_resource)
        event["cleanup"]["outcome"] = "kept_always"
        event["cleanup"].pop("runtime_identity")
        event["what"].pop("runtime_identity")
        event["what"]["location"] = "/work/app"
        validate_memory_event(event)
        reading = {
            "schema_version": 1, "event_id": "r1", "event_type": "resource_observation",
            "what": {"id": "r", "kind": "reading", "location": "/work/app"},
            "why": "Point reading for the session.",
            "claim": "observed",
            "agent": {"harness": "cursor", "session_id": "s"},
            "project": {"id": "p"},
            "created": {"at": "2026-11-22T00:00:00Z", "source": "observed"},
            "can_go_when": "Keep as evidence.",
            "evidence_ids": ["ps"],
            "correction_of": None,
            "resource_observation": {
                "scope": "session", "observed_at": "2026-11-22T00:00:00Z", "source": "tracectl",
                "attribution": "session",
                "readings": [{"dimension": "processes", "name": "Owned processes", "value": 1, "unit": "count"}],
            },
        }
        validate_memory_event(reading)
        reading["resource_observation"]["readings"][0]["dimension"] = "network"
        with self.assertRaises(SchemaError):
            validate_memory_event(reading)


class FootprintProvenanceTests(unittest.TestCase):
    def test_scratch_follows_time_not_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            named = root / "prettier-ancient"
            named.write_text("old")
            plain = root / "session-note"
            plain.write_text("new")
            future = snapshot_scratch([root], session_started_at="2099-01-01T00:00:00Z")
            self.assertEqual(future, {})
            past = snapshot_scratch([root], session_started_at="2000-01-01T00:00:00Z")
            self.assertIn(str(plain), past)
            self.assertIn(str(named), past)

    def test_measurement_roots_are_platform_scope_not_tool_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "Library" / "Caches").mkdir(parents=True)
            (home / ".npm").mkdir()
            (home / ".cache").mkdir()
            previous = os.environ.pop("XDG_CACHE_HOME", None)
            try:
                roots = {str(path) for path in measurement_cache_roots(home)}
            finally:
                if previous is not None:
                    os.environ["XDG_CACHE_HOME"] = previous
            self.assertIn(str(home / "Library" / "Caches"), roots)
            self.assertIn(str(home / ".cache"), roots)
            self.assertNotIn(str(home / ".npm"), roots)

    def test_home_cache_candidates_distinguish_growth_unknown_and_unreadable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            home, project = root / "home", root / "project"
            cache, unreadable = home / ".npm-style", home / ".cache"
            cache.mkdir(parents=True)
            unreadable.mkdir()
            # An existing nested home subtree (present on macOS by default);
            # created here so the expectation does not depend on the host.
            (home / "Library" / "Preferences").mkdir(parents=True)
            project.mkdir()
            file = cache / "blob"
            file.write_bytes(b"x" * 4096)
            small = home / ".small"
            small.write_bytes(b"test")
            old_time = datetime.now(timezone.utc) - timedelta(minutes=4)
            start = old_time + timedelta(minutes=1)
            during = start + timedelta(seconds=20)
            end = during + timedelta(seconds=20)
            for path in (file, cache, small):
                os.utime(path, (old_time.timestamp(), old_time.timestamp()))
            with patch.dict(os.environ, {"HOME": str(home)}), \
                 patch("trace_runtime.storage.measure_tree", return_value=None) as measure:
                open_session(project, session_id="cache", project_id="p", captured_at=start.isoformat(),
                             platform_cache_roots=[unreadable], tmp_dirs=[], process_rows=[
                                 _fact(981512, 1, 981512, "existing", "/", old_time.isoformat()),
                             ])
                (cache / "blob").write_bytes(b"y" * 148_000)
                os.utime(file, (during.timestamp(), during.timestamp()))
                # Opening an existing file changes its mtime without touching its parent.
                self.assertEqual(int(cache.stat().st_mtime), int(old_time.timestamp()))
                new_cache = home / ".new-cache"
                new_cache.mkdir()
                new_file = new_cache / "blob"
                new_file.write_bytes(b"z" * 140_000)
                for path in (new_cache, new_file):
                    os.utime(path, (during.timestamp(), during.timestamp()))
                small.write_text("changed")
                os.utime(small, (during.timestamp(), during.timestamp()))
                closed = close_session(project, session_id="cache", stop=False, ended_at=end.isoformat(),
                                       platform_cache_roots=[unreadable], tmp_dirs=[])
            outside = closed["outside_project"]
            self.assertEqual([part["name"] for part in outside["measured_growth"]], [str(cache)])
            self.assertEqual(outside["measured_growth"][0]["witness"], str(file))
            self.assertEqual(outside["measured_growth_bytes"], outside["measured_growth"][0]["bytes"])
            self.assertEqual([part["name"] for part in outside["unknown_start"]], [str(new_cache)])
            self.assertNotIn("bytes", outside["unknown_start"][0])
            self.assertEqual([part["name"] for part in outside["unmeasured"]], [str(unreadable)])
            self.assertTrue(outside["unmeasured"][0]["reason"])
            self.assertNotIn("reliability", closed["dimensions"]["storage"])
            self.assertIsNotNone(closed["health"]["score"])
            # The nested home mark also sizes the existing Library subtree so
            # later nested writes can be compared to a known start.
            self.assertEqual({call.args[0] for call in measure.call_args_list},
                             {unreadable, home / "Library"})

    def test_unattributed_footprint_budget_exhaustion_does_not_mark_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            (home / ".entry").mkdir()
            with patch.dict(os.environ, {"HOME": str(home)}), \
                 patch("trace_runtime.hook_lifecycle.START_FOOTPRINT_BUDGET_SECONDS", 0), \
                 patch("trace_runtime.hook_lifecycle.END_FOOTPRINT_BUDGET_SECONDS", 0):
                open_session(project, session_id="budget", project_id="p",
                             platform_cache_roots=[], tmp_dirs=[])
                closed = close_session(project, session_id="budget", stop=False, tmp_dirs=[])
            self.assertFalse(closed["outside_project"]["lower_bound"])
            self.assertTrue(any("budget exhausted" in row["reason"]
                                for row in closed["outside_project"]["unmeasured"]))
            self.assertNotIn("reliability", closed["dimensions"]["storage"])

    def test_harness_reported_cache_measurement_gap_is_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            home, project, cache = root / "home", root / "project", root / "reported-cache"
            home.mkdir()
            project.mkdir()
            cache.mkdir()
            start = datetime.now(timezone.utc) - timedelta(minutes=2)
            end = start + timedelta(seconds=30)
            with patch.dict(os.environ, {"HOME": str(home)}), \
                 patch("trace_runtime.storage.measure_tree", return_value=None):
                open_session(project, session_id="reported", project_id="p", captured_at=start.isoformat(),
                             cache_paths=[str(cache)], platform_cache_roots=[], tmp_dirs=[])
                closed = close_session(project, session_id="reported", stop=False, ended_at=end.isoformat())
            self.assertTrue(closed["outside_project"]["lower_bound"])
            self.assertEqual(closed["dimensions"]["storage"]["reliability"], "partial")

    def test_cache_paths_reject_relative_and_skip_trace_state(self):
        with self.assertRaises(ValueError):
            cache_paths_from_json({"cache_paths": ["relative/cache"]})
        paths = cache_paths_from_json({
            "cache_paths": ["/tmp/trace-cache-scope", "/tmp/project/.trace/cache"],
        })
        self.assertEqual([str(path) for path in paths], ["/tmp/trace-cache-scope"])

    def test_cache_growth_and_scratch_use_the_session_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "proj"
            cache = root / "cache"
            scratch = root / "scratch"
            project.mkdir()
            cache.mkdir()
            scratch.mkdir()
            old = scratch / "prettier-ancient"
            old.write_text("leave-me")
            time.sleep(1.1)
            (cache / "blob").write_bytes(b"x" * 4096)
            open_session(
                project,
                session_id="s-cache",
                project_id="p",
                metrics={"processes": 0, "disk_bytes": 0},
                measure_footprint=True,
                cache_paths=[str(cache)],
                platform_cache_roots=[],
                tmp_dirs=[scratch],
            )
            (cache / "blob").write_bytes(b"y" * 200_000)
            created = scratch / "plain-scratch"
            created.write_bytes(b"z" * 100_000)
            closed = close_session(
                project,
                session_id="s-cache",
                metrics={"processes": 0, "disk_bytes": 0},
                stop=False,
                measure_footprint=True,
            )
            outside = closed["outside_project"]
            names = {part["name"] for part in outside["parts"]}
            self.assertGreater(outside["bytes"], 0)
            self.assertIn(str(cache), names)
            self.assertIn(str(created), names)
            self.assertEqual([part["name"] for part in outside["unknown_start"]], [str(created)])
            self.assertNotIn("bytes", outside["unknown_start"][0])
            self.assertNotIn(str(old), names)
            self.assertFalse(any("prettier" in name for name in names))


class TokenBudgetTests(unittest.TestCase):
    def test_agent_helper_cli_is_rejected_without_creating_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([sys.executable, str(CLI), "brief"], cwd=tmp,
                                  capture_output=True, text=True, check=False, env=dict(os.environ, HOME=tmp))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Agent operations use the Trace MCP server", proc.stderr)
            self.assertFalse((Path(tmp) / ".trace").exists())

    def test_unknown_cache_size_without_provenance_is_context(self):
        report = diff_footprint(
            {"/Users/x/.npm": None},
            {"/Users/x/.npm": None},
            {},
            {},
        )
        self.assertFalse(report["lower_bound"])
        self.assertEqual(report["measured_growth_bytes"], 0)
        self.assertEqual(report["unmeasured"][0]["status"], "unmeasured")
        self.assertTrue(report["unmeasured"][0]["reason"])

    def test_nested_home_growth_is_measured_without_resource_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            project = Path(tmp) / "project"
            home.mkdir()
            project.mkdir()
            nested = home / "opaque" / "one" / "two" / "three" / "four"
            nested.mkdir(parents=True)
            before = "2026-01-01T00:00:00Z"
            after = "2026-01-01T00:00:02Z"
            with patch.dict(os.environ, {"HOME": str(home)}):
                mark = footprint_mark(project, [], time.monotonic() + 5)
                payload = nested / "blob"
                payload.write_bytes(b"x" * 200_000)
                stamp = datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc).timestamp()
                os.utime(payload, (stamp, stamp))
                changed = changed_footprint(mark, project, before, after, {},
                                            time.monotonic() + 5, [])
            report = footprint_report(changed)
            self.assertGreater(report["measured_growth_bytes"], 0)
            self.assertTrue(report["measured_growth"][0]["candidate"])

    def test_large_directory_mark_is_compact_and_still_finds_new_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"; home.mkdir()
            project = Path(tmp) / "project"; project.mkdir()
            large = home / "opaque"; large.mkdir()
            for index in range(5000):
                (large / f"child-{index:04d}").write_text("x")
            before = "2026-01-01T00:00:00Z"
            after = "2026-01-01T00:00:02Z"
            with patch.dict(os.environ, {"HOME": str(home)}):
                mark = footprint_mark(project, [], time.monotonic() + 10)
                raw_size = len(json.dumps(mark).encode())
                self.assertLess(raw_size, 64 * 1024)
                child = large / "created-during-session"
                child.write_bytes(b"x" * 256_000)
                stamp = datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc).timestamp()
                os.utime(child, (stamp, stamp))
                changed = changed_footprint(mark, project, before, after, {}, time.monotonic() + 10, [])
            report = footprint_report(changed)
            self.assertTrue(any(row.get("candidate") for row in report["measured_growth"]))
            self.assertLess(raw_size, 64 * 1024)

    def test_tmp_baseline_compacts_large_child_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(1000):
                (root / f"scratch-{index:04d}").write_text("x")
            baseline = snapshot_tmp_baseline([root], budget_s=10)
            self.assertEqual(baseline["children_count"], 1000)
            self.assertNotIn("children", baseline)
            self.assertEqual(baseline["sizes"], {})

    def test_unlinked_unknown_start_is_context_not_partial(self):
        report = footprint_report([{"name": "/home/other", "status": "unknown_start",
                                    "reason": "Starting byte size unavailable"}])
        self.assertFalse(report["lower_bound"])
        self.assertEqual(report["unknown_start"][0]["name"], "/home/other")
        linked = footprint_report([{"name": "/home/owned", "status": "unmeasured",
                                    "candidate": True, "reason": "Sizing budget exhausted"}])
        self.assertTrue(linked["lower_bound"])


if __name__ == "__main__":
    unittest.main()
