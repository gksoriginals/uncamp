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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.footprint import diff_footprint, is_ephemeral_root
from shared.health import close_session, open_session
from shared.hook_queue import append_record, drain_hooks
from shared.index import load_index, upsert_project
from shared.schemas import SchemaError, validate_memory_event
from shared.session_contract import score_session
from shared.workloads import ProcessFact, plan_stops, stop_session_workloads

HOOK = ROOT / "hooks" / "enqueue.py"
INSTALLER = ROOT / "install_project.py"
CLI = ROOT / "shared" / "scripts" / "tracectl"
RECORD = ROOT / "memory-writer" / "scripts" / "record.py"


def _fact(pid, ppid, pgid, command, cwd, started="t0", kind="process"):
    return ProcessFact(pid, ppid, pgid, started, cwd, command, kind)


class HealthScoreTests(unittest.TestCase):
    def test_back_to_baseline_and_off_count(self):
        baseline = {"processes": 0, "ports": 0, "containers": 0, "simulators": 0,
                    "memory_bytes": 0, "cpu_percent": 0, "disk_bytes": 10}
        same = score_session(baseline, baseline, tokens={"trace": 12, "session": 40})
        self.assertTrue(same["health"]["passed"])
        self.assertEqual(same["health"]["label"], "Back to baseline")
        self.assertEqual(same["health"]["score"], 100)
        self.assertEqual(same["tokens"]["trace"], 12)
        later = dict(baseline)
        later["processes"] = 2
        later["disk_bytes"] = 50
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
            self.assertEqual(closed["health"]["label"], "Back to baseline")
            self.assertEqual(closed["tokens"]["session"], 9)
            raw = json.loads((root / ".trace" / "sessions" / "s-1.json").read_text())
            self.assertEqual(raw["schema_version"], 1)
            self.assertIn("dimensions", raw)


class StopPolicyTests(unittest.TestCase):
    def test_tree_group_and_detached_daemon_keep_and_stranger(self):
        project = "/work/app"
        parent = _fact(10, 1, 10, "npm exec nx serve", project)
        child = _fact(11, 10, 10, "node worker", project)
        daemon = _fact(12, 1, 99, "/usr/bin/esbuild --service", project)
        keep = _fact(13, 1, 13, "vite --port 8080", project)
        stranger = _fact(14, 1, 14, "unrelated editor", "/other")
        live = [parent, child, daemon, keep, stranger]
        signals = []
        result = stop_session_workloads(
            [parent],
            project_root=project,
            session_started_at="t0",
            keep_pids={13},
            live=live,
            signal_one=lambda pid, sig: signals.append(("one", pid, sig)),
            signal_group=lambda pgid, sig: signals.append(("group", pgid, sig)),
        )
        stopped = {row["pid"] for row in result["stopped"]}
        kept = {row["pid"] for row in result["kept"]}
        self.assertEqual(stopped, {10, 11, 12})
        self.assertEqual(kept, {13})
        self.assertNotIn(14, stopped)
        self.assertNotIn(14, kept)
        self.assertIn(("group", 10, 15), signals)
        self.assertTrue(any(item[0] == "one" and item[1] == 12 for item in signals))
        self.assertFalse(any(item[1] == 14 for item in signals if item[0] == "one"))

    def test_reused_pid_is_not_signaled(self):
        project = "/work/app"
        expected = _fact(10, 1, 10, "nx serve", project, started="t0")
        reused = _fact(10, 1, 10, "nx serve", project, started="t1")
        to_stop, kept = plan_stops([expected], [reused], project_root=project, session_started_at="t0")
        self.assertEqual(to_stop, [])
        self.assertEqual(kept, [])

    def test_real_process_group_and_detached_daemon(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "app"
            other = Path(tmp) / "other"
            project.mkdir()
            other.mkdir()
            parent = subprocess.Popen(
                [sys.executable, "-c",
                 "import os,sys,time,subprocess; os.setpgrp(); "
                 "subprocess.Popen([sys.executable,'-c','import time; time.sleep(40)']); "
                 "time.sleep(40)  # nx"],
                cwd=project, start_new_session=True,
            )
            detached = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)  # esbuild"],
                cwd=project, start_new_session=True,
            )
            keep = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)  # vite"],
                cwd=project, start_new_session=True,
            )
            stranger = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(40)"],
                cwd=other, start_new_session=True,
            )
            spawned = [parent, detached, keep, stranger]
            try:
                time.sleep(0.4)
                from shared.workloads import hydrate_cwd, list_processes
                table = list_processes()
                child = next((row for row in table if row.ppid == parent.pid), None)
                self.assertIsNotNone(child, "child in the nx process group was not visible")
                wanted = {parent.pid, child.pid, detached.pid, keep.pid, stranger.pid}
                table = hydrate_cwd(table, wanted)
                by_pid = {row.pid: row for row in table}
                owned = by_pid[parent.pid]
                result = stop_session_workloads(
                    [owned], project_root=str(project), keep_pids={keep.pid}, live=table,
                )
                deadline = time.time() + 3
                while time.time() < deadline and any(
                    proc.poll() is None for proc in (parent, detached)
                ):
                    time.sleep(0.05)
                self.assertIsNotNone(parent.poll(), "session parent still running")
                still = {row.pid for row in list_processes()}
                self.assertNotIn(parent.pid, still)
                self.assertNotIn(child.pid, still)
                self.assertNotIn(detached.pid, still)
                self.assertIn(keep.pid, still)
                self.assertIn(stranger.pid, still)
                self.assertIn(detached.pid, {row["pid"] for row in result["stopped"]})
                self.assertIn(keep.pid, {row["pid"] for row in result["kept"]})
            finally:
                for proc in spawned:
                    if proc.poll() is None:
                        proc.kill()
                for proc in spawned:
                    proc.wait(timeout=2)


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
            run = subprocess.run(
                [sys.executable, str(project / ".trace" / "hooks" / "enqueue.py"), "--event", "sessionEnd"],
                input=b'{"session_id":"s"}',
                capture_output=True,
                env=dict(os.environ, TRACE_HOME=str(project / "home"), TRACE_PROJECT=str(project)),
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
            (broken / "enqueue.py").write_text("from resolve_shared import load_shared\n", encoding="utf-8")
            env = dict(os.environ, TRACE_FORCE_PROJECT_HOOKS="1", TRACE_HOME=str(project / "trace-home"))
            subprocess.run(
                [sys.executable, str(INSTALLER), "--project", str(project), "--agents", "cursor"],
                check=True, env=env,
            )
            text = (broken / "enqueue.py").read_text(encoding="utf-8")
            self.assertIn("def _append", text)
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


class TokenBudgetTests(unittest.TestCase):
    def test_brief_is_a_short_entry_point(self):
        proc = subprocess.run([sys.executable, str(CLI), "brief"], capture_output=True, text=True, check=True)
        text = proc.stdout
        self.assertLess(len(text), 700)
        self.assertIn("session-end", text)
        self.assertIn("drain-hooks", text)
        self.assertNotIn("schemas.py", text)
        self.assertNotIn("SKILL.md", text)

    def test_unknown_cache_size_is_a_lower_bound(self):
        report = diff_footprint(
            {"/Users/x/.npm": None},
            {"/Users/x/.npm": None},
            {},
            {},
        )
        self.assertTrue(report["lower_bound"])
        self.assertIsNone(report["parts"][0]["bytes"])


if __name__ == "__main__":
    unittest.main()
