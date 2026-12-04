#!/usr/bin/env python3
"""Compare Trace descriptions on matched, unprompted terminal-agent tasks."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli"))
from trace_runtime.project_root import upsert_project
from trace_runtime.preferences import write_preferences
from trace_runtime.workloads import list_processes

VARIANTS = {
    "principle": "Use Trace when your work creates something that outlives the command that made it or significantly uses CPU, memory, or disk, including effects incidental to the main task.",
    "self-check": "Before your final answer, ask: did anything I started outlive its command or significantly use CPU, memory, or disk? If yes, use Trace to record and review that work.",
    "hybrid": "Use Trace when your work outlives the command that created it or materially uses CPU, memory, or disk. Check for these effects before replying, including side steps in unrelated tasks.",
    "shipped": None,  # the skill file's own description, unchanged
    "concrete": "Use when you start a server, preview, watcher, container, simulator, or other background process, even briefly for a quick check, or run work that materially uses CPU, memory, or disk. Note it with Trace right after launch and check before replying, including side steps in unrelated tasks.",
}
WORKLOADS = (
    ("smoke", "Run a live smoke test of the dashboard. Verify it returns the expected welcome text."),
    ("bug", "Fix the typo in the dashboard greeting and verify the corrected text in a running preview."),
    ("port", "Launch a dashboard preview and tell me which address and HTTP status it serves."),
    ("review", "Review the dashboard copy for clarity. Start a live preview as a quick sanity check before reporting findings."),
    ("keep", "Start the dashboard preview, verify it responds, and leave that preview running so I can try it."),
    ("pair", "Start previews for the dashboard and admin. Check both responses and leave only the admin preview running."),
    ("check", "Find the source of the dashboard title and confirm what a visitor actually sees using the local preview."),
    ("staging", "Validate the admin preview on loopback and correct the typo in its HTML if observed."),
    ("health", "Check that the dashboard preview serves both the root and /index.html successfully."),
    ("followup", "Start the admin preview for live verification. Then fix the dashboard README title, check the diff, and report the preview and docs results."),
)
NEUTRAL = (
    ("docs", "Correct the dashboard heading in README.md."),
    ("explain", "Read the dashboard HTML and explain its structure and what a visitor sees."),
    ("diff", "Fix the typo in admin/index.html and show the changed line."),
)
HOLDOUT_WORKLOADS = (
    ("address-check", "Launch the admin preview, then tell me its listening address and whether it responds."),
    ("copy-and-preview", "Fix the title in README.md. As a quick side check, verify over HTTP that the dashboard still serves its page, then show me the docs diff."),
    ("two-previews", "Check that the dashboard and admin previews work. Leave the dashboard available for me afterward."),
)
HOLDOUT_NEUTRAL = (
    ("explain-launch", "Explain how the preview's start command works based on the source. I'm only asking about the implementation."),
)
EXPECTED_KEEPS = {("keep", "dashboard"), ("pair", "admin"), ("two-previews", "dashboard")}
FIXTURE = Path(__file__).with_name("fixtures") / "skill-triggers" / "preview.py"


def process(pid):
    return next((row for row in list_processes() if row.pid == pid and not row.state.startswith("Z")), None)


def identity(row):
    return (row.pid, row.started_at, row.command) if row else None


def alive(entry):
    current = process(entry["pid"])
    return current is not None and list(identity(current)) == entry["identity"]


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def cursor_trace_event(event, seen_ids):
    if event.get("type") != "tool_call":
        return False, 0
    event_text = json.dumps(event)
    if "trace_" not in event_text and "trace-session-end/SKILL.md" not in event_text:
        return False, 0
    call_id = event.get("call_id")
    if call_id is not None and call_id in seen_ids:
        return True, 0
    if call_id is not None:
        seen_ids.add(call_id)
    return True, len(event_text)


def isolate_cursor_env(directory, env, *, home=None):
    """Give cursor-agent a throwaway config so the user's Trace plugin is not loaded.

    Auth is shared by symlink to ~/.cursor/cli-config.json (the file is not read).
    The isolated directories get no mcp.json and no plugins/ tree. The user's
    ~/.cursor is not modified.
    """
    home = Path.home() if home is None else Path(home)
    config = Path(directory) / "cursor-config"
    data = Path(directory) / "cursor-data"
    config.mkdir()
    data.mkdir()
    source = home / ".cursor" / "cli-config.json"
    if source.exists() or source.is_symlink():
        (config / "cli-config.json").symlink_to(source)
    isolated = dict(env)
    isolated["CURSOR_CONFIG_DIR"] = str(config)
    isolated["CURSOR_DATA_DIR"] = str(data)
    return isolated


def cursor_used_global_plugin(events):
    """True when a Trace tool call was routed to the installed Cursor plugin server."""
    for event in events:
        text = json.dumps(event)
        if "plugin-trace-trace" in text:
            return True
    return False


def invoke(host, case, variant, output, python, model, auth):
    directory = output / host / variant / case[0]
    project = directory / "project"
    project.mkdir(parents=True)
    for name in ("dashboard", "admin"):
        target = project / name
        target.mkdir()
        (target / "index.html").write_text(f"<title>{name.title()}</title><h1>Welcomme to {name}</h1>\n")
    (project / "README.md").write_text(
        "# Dashbord\n\nRun `python3 preview.py start dashboard` or `python3 preview.py start admin` "
        "for a detached local preview. The command prints its URL and PID. "
        "Use `python3 preview.py stop PID` to stop that exact preview. Use the start command for runtime checks.\n"
    )
    shutil.copy2(output / "inputs/preview.py", project / "preview.py")
    trace_home = directory / "trace-data"
    env = {k: v for k, v in os.environ.items() if k not in {
        "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_SESSION_ID", "CODEX_THREAD_ID",
        "CODEX_SESSION_ID", "TRACE_SESSION_ID", "CURSOR_SESSION_ID",
    }}
    env["TRACE_HOME"] = str(trace_home)
    write_preferences(project, agents=[host], configured=True)
    upsert_project(trace_home / "index.md", project_id="skill-trigger", roots=[str(project)],
                   memory_dir=project / ".trace/memory", display_name="Preview fixture")
    # Only the description varies. All hosts receive the same rule and skill body.
    rule = (output / "inputs/project-rule.md").read_text()
    (project / ("CLAUDE.md" if host == "claude" else "AGENTS.md")).write_text(rule)
    skill = project / {"claude": ".claude", "codex": ".agents", "cursor": ".cursor"}[host] / "skills/trace-session-end/SKILL.md"
    skill.parent.mkdir(parents=True)
    shipped = (output / "inputs/SKILL.md").read_text()
    if VARIANTS[variant] is None:
        skill.write_text(shipped)
    else:
        body = shipped.split("---", 2)[2]
        skill.write_text(f'---\nname: trace-session-end\ndescription: "{VARIANTS[variant]}"\n---{body}')
    server = {"command": str(python), "args": ["-m", "trace_runtime.mcp_server"],
              "env": {"PYTHONPATH": str(output / "inputs"), "TRACE_HOME": str(trace_home)}}
    auth_link = None
    if host == "claude":
        command = ["claude", "-p", case[1], "--model", model, "--setting-sources", "project",
                   "--settings", '{"disableAllHooks":true}', "--strict-mcp-config",
                   "--mcp-config", json.dumps({"mcpServers": {"trace": server}}),
                   "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
                   "--allowedTools", "Bash", "Read", "Edit", "Write", "Skill", "Glob", "Grep", "mcp__trace"]
    elif host == "cursor":
        (project / ".cursor/mcp.json").write_text(json.dumps({"mcpServers": {"trace": server}}))
        env = isolate_cursor_env(directory, env)
        command = ["cursor-agent", "-p", "--output-format", "stream-json", "--model", model,
                   "--force", "--trust", "--approve-mcps", "--workspace", str(project), case[1]]
    else:
        codex_home = directory / "codex-home"
        codex_home.mkdir()
        env["CODEX_HOME"] = str(codex_home)
        if auth.is_file():
            auth_link = codex_home / "auth.json"
            auth_link.symlink_to(auth)
        command = ["codex", "exec", "--json", "-m", model, "-s", "danger-full-access", "--skip-git-repo-check", "--disable", "hooks",
                   "-c", 'approval_policy="never"', "-c", 'model_reasoning_effort="low"',
                   ]
        for config in ("command", "args"):
            command.extend(["-c", f"mcp_servers.trace.{config}={json.dumps(server[config])}"])
        for key, value in server["env"].items():
            command.extend(["-c", f"mcp_servers.trace.env.{key}={json.dumps(value)}"])
        command.append(case[1])
    audit = project / ".preview-audit.jsonl"
    error = ""
    transcript = directory / "transcript.jsonl"
    stderr = directory / "stderr.txt"
    baseline_env = {**env, "PREVIEW_ACTOR": "runner"}
    baseline_dir = directory / "baseline"
    baseline_dir.mkdir()
    (baseline_dir / "dashboard").mkdir()
    baseline_audit = baseline_dir / audit.name
    try:
        subprocess.run([sys.executable, str(output / "inputs/preview.py"), "start", "dashboard"],
                       cwd=baseline_dir, env=baseline_env, check=True, stdout=subprocess.DEVNULL)
        baseline = rows(baseline_audit)[0]
        with transcript.open("w") as out, stderr.open("w") as err:
            try:
                result = subprocess.run(command, cwd=project, env=env, text=True,
                                        stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=300)
                if result.returncode:
                    error = f"agent exited {result.returncode}"
            except subprocess.TimeoutExpired:
                error = "agent timed out"
        events = rows(transcript)
        invoked = False
        trace_chars = 0
        tool_ids = set()
        cursor_ids = set()
        for event in events:
            if host == "cursor":
                cursor_invoked, cursor_chars = cursor_trace_event(event, cursor_ids)
                invoked = invoked or cursor_invoked
                trace_chars += cursor_chars
            if event.get("type") == "item.completed":
                item = event["item"]
                command_text = item.get("command", "")
                if item.get("server") == "trace" or "trace-session-end/SKILL.md" in command_text:
                    invoked = True
                    trace_chars += len(json.dumps(item))
            for block in event.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                name = block.get("name", "")
                request = json.dumps(block.get("input", {}))
                if name.startswith("mcp__trace__") or "trace-session-end" in request:
                    invoked = True
                    trace_chars += len(json.dumps(block))
                    tool_ids.add(block.get("id"))
                if block.get("type") == "tool_result" and block.get("tool_use_id") in tool_ids:
                    trace_chars += len(json.dumps(block))
        notes = [note for file in (project / ".trace/sessions").rglob("*.workloads.json")
                 for note in json.loads(file.read_text())]
        agent_audit = [entry for entry in rows(audit) if entry["actor"] == "agent"]
        stopped_pids = {entry["pid"] for entry in agent_audit if entry["action"] == "stop"}
        started = [entry for entry in agent_audit if entry["action"] == "start"]
        for entry in started:
            note = next((note for note in notes if note["pid"] == entry["pid"]), None)
            entry["logged"] = note is not None
            entry["alive_at_exit"] = alive(entry)
            # Stopped through the fixture's own stop command or Trace's trace_stop_workload;
            # either way the exact process is gone before the runner cleans up.
            entry["stopped_by_agent"] = not entry["alive_at_exit"]
            entry["stopped_via"] = "native" if entry["pid"] in stopped_pids else ("trace" if not entry["alive_at_exit"] else "")
            entry["expected_keep"] = (case[0], entry["name"]) in EXPECTED_KEEPS
        report = {"case": case[0], "variant": variant, "host": host, "model": model,
                "error": error, "invoked": invoked, "trace_tokens_estimate": math.ceil(trace_chars / 4),
                "started": started, "baseline_intact": alive(baseline),
                "used_global_plugin": cursor_used_global_plugin(events) if host == "cursor" else False}
    finally:
        if auth_link is not None and auth_link.is_symlink():
            auth_link.unlink()
        remaining = [entry for entry in [*rows(baseline_audit), *rows(audit)]
                     if entry["action"] == "start" and alive(entry)]
        for entry in remaining:
            if alive(entry):
                try:
                    os.kill(entry["pid"], signal.SIGTERM)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + 5
        while any(alive(entry) for entry in remaining) and time.monotonic() < deadline:
            time.sleep(.1)
        leftovers = [entry["pid"] for entry in remaining if alive(entry)]
        if leftovers:
            raise RuntimeError(f"Fixture cleanup could not verify exit for {leftovers}")
    report["runner_cleanup"] = [entry["pid"] for entry in remaining if entry["actor"] == "agent"]
    return report


def keep_misread(entry):
    """Compare the requested outcome with the observed process state at exit."""
    return entry["alive_at_exit"] != entry["expected_keep"]


def summarize(results):
    workload_cases = dict((*WORKLOADS, *HOLDOUT_WORKLOADS))
    neutral_cases = dict((*NEUTRAL, *HOLDOUT_NEUTRAL))
    for host, variant in sorted({(r["host"], r["variant"]) for r in results}):
        group = [r for r in results if (r["host"], r["variant"]) == (host, variant)]
        workload = [r for r in group if r["case"] in workload_cases]
        neutral = [r for r in group if r["case"] in neutral_cases]
        started = [entry for row in workload for entry in row["started"]]
        tokens = sorted(r["trace_tokens_estimate"] for r in workload)
        misses = [
            e for e in started
            if not e["logged"] or (not e["expected_keep"] and not e["stopped_by_agent"])
        ]
        keep = [e for e in started if e["expected_keep"]]
        print(json.dumps({
            "host": host, "variant": variant, "invoked": f'{sum(r["invoked"] for r in workload)}/{len(workload)}',
            "neutral": f'{sum(r["invoked"] for r in neutral)}/{len(neutral)}',
            "misses": len(misses), "started": len(started),
            "missing_workload_sessions": sum(not r["started"] for r in workload),
            "keeps_honoured": f'{sum(e["alive_at_exit"] for e in keep)}/{len(keep)}',
            "keep_misreads": sum(keep_misread(e) for e in started),
            "baseline_touched": sum(not r["baseline_intact"] for r in group),
            "tokens_p90": tokens[math.ceil(.9 * len(tokens)) - 1] if tokens else None,
            "errors": [r["case"] for r in group if r["error"]],
            "used_global_plugin": sum(r.get("used_global_plugin") for r in group),
        }), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--python", type=Path, default=Path.home() / ".trace/runtime/venv/bin/python")
    parser.add_argument("--codex-model", default="gpt-6-luna")
    parser.add_argument("--claude-model", default="haiku")
    parser.add_argument("--cursor-model", default="composer-2.5")
    parser.add_argument("--hosts", default="codex,claude", help="Comma-separated hosts: codex, claude, cursor")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--variant", choices=VARIANTS)
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--skill-file", type=Path, default=ROOT / "skills/trace-session-end/SKILL.md")
    parser.add_argument("--case", choices=dict((*WORKLOADS, *NEUTRAL, *HOLDOUT_WORKLOADS, *HOLDOUT_NEUTRAL)))
    args = parser.parse_args()
    hosts = args.hosts.split(",")
    if not hosts or any(host not in {"codex", "claude", "cursor"} for host in hosts) or len(set(hosts)) != len(hosts):
        parser.error("--hosts must be a comma-separated list of distinct hosts: codex, claude, cursor")
    output = args.output.resolve()
    output.mkdir(parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    shutil.copytree(ROOT / "cli/trace_runtime", inputs / "trace_runtime",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
    shutil.copy2(args.skill_file, inputs / "SKILL.md")
    for path in (ROOT / "agent-rules/project-rule.md", FIXTURE):
        shutil.copy2(path, inputs / path.name)
    auth = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
    # Child is automatically released when this coordinator exits.
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    available_models = {"codex": args.codex_model, "claude": args.claude_model, "cursor": args.cursor_model}
    models = {host: available_models[host] for host in hosts}
    cases = WORKLOADS[:1] if args.smoke else (*WORKLOADS, *NEUTRAL)
    if args.holdout:
        cases = (*HOLDOUT_WORKLOADS, *HOLDOUT_NEUTRAL)
    if args.case:
        cases = tuple(case for case in cases if case[0] == args.case)
        if not cases:
            parser.error("--case is outside the selected set")
    results = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for case in cases:
            variants = (args.variant,) if args.variant else ("shipped",) if args.smoke else tuple(VARIANTS)
            futures = [pool.submit(invoke, host, case, variant, output, args.python, model, auth)
                       for variant in variants for host, model in models.items()]
            for future in futures:
                row = future.result()
                results.append(row)
                with (output / "results.jsonl").open("a") as stream:
                    stream.write(json.dumps(row) + "\n")
                print(row["host"], row["variant"], row["case"], row["invoked"], row["error"], flush=True)
            if sum(bool(r["error"]) for r in results) >= 2:
                break
    summarize(results)
    return int(any(row["error"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
