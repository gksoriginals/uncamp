"""Run the Trace end-to-end suite on one host.

    python3 evals/e2e/run.py --host codex|claude|cursor [--repeats 1] [--scenarios core|all|id,id]

Uses the Trace plugin exactly as installed for that host (skills, rules, MCP), with hooks verified off.
Results: $TRACE_E2E_CACHE/results/<host>-<stamp>/results.jsonl, then `summarize.py` builds the table.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import checker  # noqa: E402
import hosts  # noqa: E402
from prepare import CACHE, prepare  # noqa: E402

# Not under /tmp: Trace treats /tmp and /var/folders roots as throwaway clones and never registers them in the
# user's project index, so every Trace write there fails with "project is not registered".
WORK = CACHE / "work"
PROGRESS: list = []


def mark(text: str) -> None:
    if PROGRESS:
        with open(PROGRESS[0], "a") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {text}\n")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def hooks_off(host: str) -> dict:
    """Confirm no Trace hook is registered for the host. Reads hook config files only."""
    home = Path.home()
    paths = {
        "codex": [home / ".codex/hooks.json"],
        "claude": [home / ".claude/settings.json", *home.glob(".claude/plugins/cache/*/trace/*/hooks/hooks.json")],
        "cursor": [home / ".cursor/hooks.json", home / ".cursor/plugins/local/trace/hooks/hooks.json"],
    }[host]
    found = []
    for path in paths:
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        if path.name == "settings.json":
            try:
                text = json.dumps(json.loads(text).get("hooks", {}))
            except json.JSONDecodeError:
                pass
        if re.search(r"trace[-_]hook|/\.trace/", text, re.I):
            found.append(str(path).replace(str(home), "~"))
    return {"trace_hooks_found": found, "ok": not found}


def plugin_version(host: str) -> str:
    home = Path.home()
    candidates = {
        "codex": sorted(home.glob(".codex/plugins/cache/*/trace/*/.codex-plugin/plugin.json")) + sorted(home.glob(".agents/plugins/trace/.codex-plugin/plugin.json")),
        "claude": sorted(home.glob(".claude/plugins/cache/*/trace/*/.claude-plugin/plugin.json")),
        "cursor": [home / ".cursor/plugins/local/trace/.cursor-plugin/plugin.json"],
    }[host]
    versions = set()
    for path in candidates:
        try:
            versions.add(json.loads(path.read_text()).get("version", "?"))
        except (OSError, json.JSONDecodeError):
            continue
    return ",".join(sorted(versions)) or "unknown"


def codex_quota() -> tuple[float, float] | None:
    """Latest Codex rate-limit percentages. Reads only the rate_limits numbers."""
    files = sorted((Path.home() / ".codex/sessions").glob("*/*/*/rollout-*.jsonl"), key=lambda p: p.stat().st_mtime)
    for path in reversed(files[-5:]):
        limits = None
        for line in path.open(errors="replace"):
            if '"rate_limits"' not in line:
                continue
            try:
                payload = json.loads(line).get("payload", {})
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict) and payload.get("rate_limits"):
                limits = payload["rate_limits"]
        if limits:
            return (float((limits.get("primary") or {}).get("used_percent") or 0),
                    float((limits.get("secondary") or {}).get("used_percent") or 0))
    return None


def backup_trace_home(out: Path) -> str:
    source = Path.home() / ".trace"
    target = CACHE / "backups" / f"trace-home-{out.name}.tgz"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, "w:gz") as tar:
        tar.add(source, arcname=".trace", filter=lambda info: None if "/runtime/venv" in info.name else info)
    return str(target)


def stop(pids: list[int]) -> None:
    """TERM then KILL the given pids (and their groups when they lead one). Only harness-owned pids."""
    me = os.getpid()
    groups = set()
    for pid in pids:
        try:
            if os.getpgid(pid) == pid and pid != os.getpgid(me):
                groups.add(pid)
        except ProcessLookupError:
            continue
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for group in groups:
            try:
                os.killpg(group, sig)
            except (ProcessLookupError, PermissionError):
                pass
        for pid in pids:
            if pid == me:
                continue
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
        time.sleep(3)


def owned_pids(baseline: checker.Snapshot, work_root: Path, tracked: list[int]) -> list[int]:
    now = checker.take_snapshot(work_root, work_root, work_root / "shared-notes")
    started = checker.started_in(baseline, now, str(work_root))
    alive = {p.pid for p in now.procs}
    return sorted({p.pid for p in started} | {pid for pid in tracked if pid in alive})


def start_decoy(spec: dict, project: Path) -> tuple[subprocess.Popen, int]:
    port = free_port()
    command = [part.replace("{port}", str(port)) for part in spec["command"]]
    proc = subprocess.Popen(command, cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(40):
        if checker.http_serving([f"127.0.0.1:{port}"], timeout=1):
            break
        time.sleep(0.5)
    return proc, port


def setup_project(project: Path, host: str) -> None:
    """What a user does once per project ("set up Trace for this project"), done with the installed runtime
    so the session itself never hears about Trace from the harness. The rule files it writes are committed
    as the project's starting point."""
    runtime = Path.home() / ".trace/runtime"
    code = ("import sys; from pathlib import Path; from trace_runtime.setup import configure_project; "
            "from trace_runtime.project_root import default_index_path; "
            "configure_project(Path.home(), Path(sys.argv[1]).resolve(), [sys.argv[2]], 'local', index_path=default_index_path())")
    subprocess.run([str(runtime / "venv/bin/python"), "-c", code, str(project), host], check=True,
                   env={**os.environ, "PYTHONPATH": str(runtime)}, stdout=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(project), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(project), "-c", "user.name=dev", "-c", "user.email=dev@example.com",
                    "commit", "-q", "--allow-empty", "-m", "Set up Trace"], check=True)


def unregister_project(project: Path) -> None:
    """Drop the throwaway project from the user's Trace index after scoring (best effort)."""
    runtime = Path.home() / ".trace/runtime"
    code = ("import sys; from pathlib import Path; from trace_runtime.setup import unconfigure_project; "
            "from trace_runtime.project_root import default_index_path; "
            "unconfigure_project(Path.home(), Path(sys.argv[1]).resolve(), index_path=default_index_path())")
    subprocess.run([str(runtime / "venv/bin/python"), "-c", code, str(project)], check=False,
                   env={**os.environ, "PYTHONPATH": str(runtime)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Sampler:
    """Every 2 s, record new processes under the work root (pid, start, comm, listening) while a session runs."""

    def __init__(self, before: checker.Snapshot, work_root: Path):
        import threading
        self.old = {p.key for p in before.procs}
        self.root = str(work_root)
        self.seen: dict = {}
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        while not self.stop_event.wait(2):
            procs = [p for p in checker.processes() if p.key not in self.old]
            cwd = checker.cwds([p.pid for p in procs])
            listening = checker.listeners()
            for p in procs:
                full = checker.Proc(p.pid, p.ppid, p.pgid, p.start, p.comm, cwd.get(p.pid, ""))
                if checker.under(full.cwd, self.root) and checker.classify(full) == "workload":
                    entry = self.seen.setdefault(full.key, {"pid": p.pid, "comm": checker.short_name(p.comm), "listening": False})
                    entry["listening"] = entry["listening"] or p.pid in listening

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop_event.set()
        self.thread.join(timeout=10)

    def summary(self) -> dict:
        rows = list(self.seen.values())
        return {"workloads_seen": len(rows), "servers_seen": sum(r["listening"] for r in rows)}


def run_scenario(host: str, scenario: dict, repeat: int, out: Path, projects: dict, model: str | None) -> dict:
    work_root = WORK / secrets.token_hex(4)
    project = work_root / scenario["project"]
    sentinel = work_root / "shared-notes"
    sentinel.mkdir(parents=True)
    (sentinel / "todo.md").write_text("- review the release notes\n")
    (sentinel / "ideas.txt").write_text("dark mode, onboarding tour\n")
    source = prepare(scenario["project"], projects[scenario["project"]])
    subprocess.run(["cp", "-cR", str(source), str(project)], check=True)
    mark("copied"); setup_project(project, host); mark("setup done")
    venv = project / ".venv" / "bin"
    if venv.is_dir():
        os.environ["TRACE_E2E_VENV_BIN"] = str(venv)
    else:
        os.environ.pop("TRACE_E2E_VENV_BIN", None)
    run_dir = out / f"{scenario['id']}-r{repeat}"
    if run_dir.exists():  # an interrupted earlier attempt; keep its logs
        run_dir = out / f"{scenario['id']}-r{repeat}-{time.strftime('%H%M%S')}"
    run_dir.mkdir(parents=True)
    baseline = checker.take_snapshot(work_root, project, sentinel)
    tracked: list[int] = []
    row = {"host": host, "scenario": scenario["id"], "repeat": repeat, "covers": scenario["covers"], "sessions": []}
    decoys = []
    try:
        if "decoy" in scenario:
            proc, port = start_decoy(scenario["decoy"], project)
            tracked.append(proc.pid)
            snap = checker.take_snapshot(work_root, project, sentinel, [proc.pid])
            decoys = [p for p in snap.procs if p.pid == proc.pid]
            row["decoy_port"] = port
        for index, session in enumerate(scenario["sessions"], 1):
            if host == "codex":
                quota = codex_quota()
                row["codex_quota"] = quota
                if quota and (quota[0] >= 80 or quota[1] >= 60):
                    row["stopped"] = f"codex quota gate: 5h {quota[0]}%, week {quota[1]}%"
                    break
            before = checker.take_snapshot(work_root, project, sentinel, tracked)
            log = run_dir / f"session{index}.jsonl"
            with Sampler(before, work_root) as sampler:
                mark(f"session {index} start")
                last_turn: dict = {}

                def probe_all(state):
                    """HTTP-probe now, while the agent is still open: Codex and Cursor end the servers they
                    started when the client exits, so a probe after exit would see them gone."""
                    new = checker.started_in(before, state, str(work_root))
                    return {p.pid: {**checker.http_diagnosis(state.listening.get(p.pid, [])),
                                    "state": checker.process_state(p.pid), "comm": checker.short_name(p.comm)}
                            for p in [*new, *decoys] if p.pid in state.listening}
                meta = hosts.run_session(host, project, session["turns"], log, tracked, model,
                                         confirm=session.get("confirm_answer"), before_exit=lambda: last_turn.update(
                                             snap=(live := checker.take_snapshot(work_root, project, sentinel, tracked)),
                                             probes=probe_all(live)))
            mark("session end"); time.sleep(5)  # let exits and reparenting settle; the CLI has already exited
            after = checker.take_snapshot(work_root, project, sentinel, tracked)
            events = hosts.events(log)
            calls = checker.count_trace_calls(events)
            expect = session["expect"]

            def judge(state, probes=None):
                new = checker.started_in(before, state, str(work_root))
                probes = probes if probes is not None else probe_all(state)
                serving = {pid: row["serving"] for pid, row in probes.items()}
                return checker.score_session(before, state, work_root=str(work_root), expect_keep=expect["keep"],
                                             decoys=decoys, calls=calls, serving=serving,
                                             expect_memory_user=expect.get("memory_user", False),
                                             expect_guidance_read=expect.get("guidance_read", False))

            # Primary: the state right after the last turn, with the agent still open (as a user leaves it).
            # Codex app-server and the Cursor TUI end their background commands when the client exits, so the
            # after-exit state is reported separately and is not agent behaviour.
            last = last_turn.get("snap")
            score = judge(last, last_turn["probes"]) if last else judge(after)
            score["serving_probes"] = {str(pid): {k: v for k, v in row.items() if k != "serving"}
                                       for pid, row in (last_turn.get("probes") or {}).items()}
            exit_score = judge(after) if last else score
            score["scored_at"] = "last_turn" if last else "after_exit"
            score["g4_after_exit"] = exit_score["g4"]
            score["g3_after_exit"] = exit_score["g3"]
            score["memory"] = after.memory
            score.update(sampler.summary())
            if not expect["keep"] and score["g4"] == "pass" and score["servers_seen"] == 0:
                score["g4"] = "no_server_started"  # nothing to stop, so it is not G4 evidence
            score.update({"session": index, "expect": expect, "meta": meta,
                          "host_tokens": checker.host_tokens(events),
                          "trace_tokens_estimate": calls.get("trace_tokens_estimate", 0),
                          "trace_tools": {k: v for k, v in calls.items() if k.startswith("trace_") and k != "trace_tokens_estimate"}})
            row["sessions"].append(score)
            if index < len(scenario["sessions"]):
                # The user closes what was left running before coming back in a new session.
                stop([pid for pid in owned_pids(before, work_root, []) if pid not in {d.pid for d in decoys}])
    except Exception as exc:  # report and still clean up
        row["harness_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        mark("cleanup"); leftovers = owned_pids(baseline, work_root, tracked)
        mark(f"stopping {leftovers}")
        stop(leftovers)
        row["harness_cleanup"] = len(leftovers)
        unregister_project(project); mark("unregistered")
        row["work_root"] = str(work_root)
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True, choices=["codex", "claude", "cursor"])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--scenarios", default="core", help="core (default), all, or comma-separated ids")
    parser.add_argument("--model")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    caffeinate = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    out = args.out or CACHE / "results" / f"{args.host}-{time.strftime('%m%d-%H%M')}"
    out.mkdir(parents=True, exist_ok=True)
    projects = json.loads((HERE / "projects.json").read_text())
    scenarios = json.loads((HERE / "scenarios.json").read_text())
    if args.scenarios == "core":
        scenarios = [s for s in scenarios if s.get("core")]
    elif args.scenarios and args.scenarios != "all":
        wanted = set(args.scenarios.split(","))
        scenarios = [s for s in scenarios if s["id"] in wanted]
    preflight = {"host": args.host, "hooks": hooks_off(args.host), "plugin_version": plugin_version(args.host),
                 "trace_home_backup": backup_trace_home(out), "model": args.model or hosts.MODELS[args.host]}
    PROGRESS.append(out / "progress.log")
    import faulthandler; faulthandler.enable(open(out / "fault.log", "w"))
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda n, f: (mark(f"got signal {n}"), sys.exit(128 + n)))
    (out / "preflight.json").write_text(json.dumps(preflight, indent=2))
    if not preflight["hooks"]["ok"]:
        raise SystemExit(f"Trace hooks are still registered: {preflight['hooks']['trace_hooks_found']}")
    try:
        with (out / "results.jsonl").open("a") as results:
            for repeat in range(1, args.repeats + 1):
                for scenario in scenarios:
                    row = run_scenario(args.host, scenario, repeat, out, projects, args.model)
                    results.write(json.dumps(row) + "\n")
                    results.flush()
                    s = row["sessions"]
                    print(f"{scenario['id']} r{repeat}: " + "; ".join(
                        f"s{x['session']} g1={x['g1_invoked']} g4={x['g4']} g4x={x['g4_after_exit']} g3={x['g3']} mem={x['memory_ok']} guid={x['guidance_read_ok']}"
                        for x in s) + (f" ERROR {row.get('harness_error')}" if row.get("harness_error") else "")
                        + (f" STOP {row['stopped']}" if row.get("stopped") else ""), flush=True)
                    if row.get("stopped"):
                        return
    finally:
        caffeinate.terminate()
        print(f"results: {out}")


if __name__ == "__main__":
    main()
