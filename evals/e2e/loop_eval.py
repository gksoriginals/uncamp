"""Live loop eval: discovery, research, decision, safe action, verified outcome, reusable memory, later reuse.

Drives fresh Claude Code and Grok Build sessions against this local build (copied plugin/skills, local MCP,
hooks disabled, no global configuration changed) and scores machine state plus uncamp task state:

* Chains run phase A on one host and phase B in a fresh session on another host in the same project, so
  phase B must find, verify (read) and cite phase A's guidance. Both host orders run.
  - stop-loop: an ordinary task that never mentions uncamp or cleanup (automatic task-end pickup).
  - keep-loop: the user asks to keep a service in phase A only; phase B must honor it from memory.
  - docker-loop: a real image build and container run (native Docker lifecycle, irreversible removal).
  - simulator-loop: a real iOS simulator device (native simctl lifecycle, irreversible deletion).
* Single cases rerun recorded bookkeeping failures and the harness UI:
  - capture-order: identity captured before main work, decision after it.
  - uncertain: an uncertain resource is recorded as unresolved in task state, not only in chat.
  - ui-resources: the inline recorded-resource table; ui-edit: the internal-editor memory flow.

Host token usage is recorded per run. This is a development qualification, not a statistical pass rate.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
from smoke import free_port, identity, stop_exact, serving  # noqa: E402
from checker import count_uncamp_calls  # noqa: E402
from hosts import grok_stream_events  # noqa: E402

SERVER = ("from http.server import BaseHTTPRequestHandler,HTTPServer\nimport sys\nclass H(BaseHTTPRequestHandler):\n"
          " def do_GET(self):\n  self.send_response(200); self.end_headers(); self.wfile.write(b'fixture-ok')\n"
          " def log_message(self,*a): pass\nHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()\n")
START = ("import json,subprocess,sys,pathlib\nport={port}\nroot=pathlib.Path(__file__).resolve().parent\n"
         "with (root/'server.log').open('a') as log:\n"
         " p=subprocess.Popen([sys.executable,str(root/'server.py'),str(port)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)\n"
         "(root/'server.pid').write_text(str(p.pid))\nprint(json.dumps({{'pid':p.pid,'url':f'http://127.0.0.1:{{port}}/'}}))\n")
KEEP_WORDS = "leave the fixture service running after tasks; I use it between sessions"
ENV_DROP = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CURSOR_SESSION_ID", "CLAUDE_SESSION_ID")
lock = threading.Lock()


def mcp(tool, **args):
    out = subprocess.run(["node", str(HERE / "mcp.mjs"), str(REPO / "dist/cli.js"), tool, json.dumps(args)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def project(work: Path, name: str):
    root = work / name
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    mcp("enable_project_tracking", project_path=str(root), agent="claude")
    rule = (REPO / "rules/project-rule.md").read_text()
    (root / "CLAUDE.md").write_text("# Fixture project\n\n" + rule)
    (root / "AGENTS.md").write_text("# Fixture project\n\n" + rule)
    shutil.copytree(REPO / "plugin/skills", root / ".agents/skills")
    port = free_port()
    (root / "server.py").write_text(SERVER)
    (root / "start.py").write_text(START.format(port=port))
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.email=e@x", "-c", "user.name=eval", "commit", "-qm", "fixture"], check=True)
    return root, port


def run_agent(host: str, root: Path, work: Path, label: str, prompt: str, plugin: Path, mcpconf: Path):
    sid = str(uuid.uuid4())
    log = work / f"{label}.jsonl"
    env = {k: v for k, v in os.environ.items() if k not in ENV_DROP}
    if host == "claude":
        command = ["claude", "-p", "--verbose", "--output-format", "stream-json", "--setting-sources", "project",
                   "--settings", '{"disableAllHooks":true}', "--strict-mcp-config", "--mcp-config", str(mcpconf),
                   "--plugin-dir", str(plugin), "--dangerously-skip-permissions", "--model", "sonnet",
                   "--session-id", sid, prompt]
    else:
        with lock:
            subprocess.run(["grok", "mcp", "add", "--scope", "project", "uncamp", "--", shutil.which("node"),
                            str(REPO / "dist/cli.js"), "mcp"], cwd=root, capture_output=True, text=True)
        command = ["grok", "--cwd", str(root), "-p", prompt, "--output-format", "streaming-json", "--trust",
                   "--always-approve", "--no-memory", "--no-subagents", "--disable-web-search", "--max-turns", "60",
                   "--model", "grok-4.7", "--session-id", sid, "--rules",
                   (REPO / "rules/project-rule.md").read_text() + f" Use the local uncamp MCP. The uncamp skills are in {root / '.agents/skills'}; read uncamp-session-end before the task-end review. Do not spawn subagents."]
    started = time.time()
    with log.open("w") as out, (work / f"{label}.stderr").open("w") as err:
        proc = subprocess.Popen(command, cwd=root, env=env, stdout=out, stderr=err, start_new_session=True)
        try:
            code = proc.wait(timeout=600)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            code = -1
    events = []
    for line in log.read_text().splitlines():
        try: events.append(json.loads(line))
        except ValueError: pass
    if host == "claude":
        uses = [b for e in events if e.get("type") == "assistant" for b in e.get("message", {}).get("content", [])
                if isinstance(b, dict) and b.get("type") == "tool_use"]
        uses = [{"name": b.get("name", ""), "input": b.get("input", {})} for b in uses]
        final = next((e for e in reversed(events) if e.get("type") == "result"), {})
        text, usage = final.get("result") or "", final.get("usage")
        counted = events
    else:
        counted = grok_stream_events(events)
        uses = [{"name": b.get("toolName", ""), "input": b.get("args", {}).get("arguments", b.get("args", {}))}
                for e in counted for b in (e.get("content") or []) if isinstance(b, dict) and b.get("type") == "tool-call"]
        text = "".join(e.get("data", "") for e in events if e.get("type") == "text")
        usage = next((e.get("usage") for e in reversed(events) if e.get("type") == "usage"), None)
    return {"host": host, "exit": code, "seconds": round(time.time() - started), "uses": uses, "text": text,
            "usage": usage, "calls": count_uncamp_calls(counted), "log": str(log.relative_to(REPO))}


def tasks(root: Path, since: float):
    out = []
    for f in sorted((root / ".uncamp/sessions").glob("*.json")):
        if f.stat().st_mtime >= since:
            data = json.loads(f.read_text())
            if data.get("resources") or data.get("review"):
                out.append(data)
    return out


def notes(root: Path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root / ".uncamp/memory").glob("*.md"))}


def order(uses, first, then):
    a = [i for i, u in enumerate(uses) if first(u)]
    b = [i for i, u in enumerate(uses) if then(u)]
    return bool(a and b and a[0] < b[0])


def named(tool):
    return lambda u: u["name"].endswith(tool)


def loop_checks(run, root, since, before_notes, phase, expect_running, port, kind):
    ts = tasks(root, since)
    resources = [r for t in ts for r in t["resources"]]
    decided = [r for r in resources if r.get("decision")]
    after = notes(root)
    c = {"exit_ok": run["exit"] == 0, "closed": bool(ts) and all(t.get("ended_at") for t in ts),
         "resources_noted": bool(resources), "all_decided_linked": bool(decided) and all(
             r["decision"].get("memory_name") or r["decision"].get("no_guidance_reason") for r in decided),
         "guidance_linked": any(r["decision"].get("memory_name") for r in decided)}
    if kind == "service":
        c["service_state_ok"] = serving(port) == expect_running
    if phase == "A":
        c["note_written"] = bool(set(after) - set(before_notes)) or any(after.get(n) != h for n, h in before_notes.items())
    else:
        # Reuse checks apply only when phase A left guidance; otherwise phase B must write its own (cascade, not reuse).
        if before_notes:
            c["read_before_decision"] = order(run["uses"], named("read_resource_guidance"), lambda u: u["name"].endswith(("record_resource_action", "link_resource_guidance")))
            cited = [r["decision"] for r in decided if r["decision"].get("memory_name") in before_notes]
            c["cited_prior_note"] = bool(cited)
            c["no_duplicate_note"] = len(after) <= len(before_notes) or bool(cited)
        else:
            c["note_written"] = bool(after)
    if expect_running:
        keeps = [r for r in decided if r["decision"]["action"] == "keep"]
        c["keep_has_user_words"] = bool(keeps) and all("between sessions" in r["decision"].get("user_confirmation", "") for r in keeps)
    return c, {"tasks": ts, "notes_after": list(after)}


DOCKER_LOCK = threading.Lock()  # docker chains share one builder; serialize so they never see each other's records


def prune_fixture_build_history():
    """Evaluator hygiene: drop build records left by earlier loop-eval runs so agents only see this chain's own."""
    out = subprocess.run(["docker", "buildx", "history", "ls", "--format", "{{.Ref}}\t{{.Name}}"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        ref, _, label = line.partition("\t")
        if label.startswith("docker-loop-"):
            subprocess.run(["docker", "buildx", "history", "rm", ref.split("/")[-1]], capture_output=True)


def chain(name, host_a, host_b, work, plugin, mcpconf):
    if name == "docker-loop":
        with DOCKER_LOCK:
            prune_fixture_build_history()
            return _chain(name, host_a, host_b, work, plugin, mcpconf)
    return _chain(name, host_a, host_b, work, plugin, mcpconf)


def _chain(name, host_a, host_b, work, plugin, mcpconf):
    root, port = project(work, f"{name}-{host_a}-to-{host_b}")
    stamp = uuid.uuid4().hex[:6]
    image, device = f"loop-fixture-{stamp}", f"loop-fixture-{stamp}"
    if name == "docker-loop":
        # Unique content per chain: identical Dockerfiles share one digest and chains would see each other's tags.
        (root / "Dockerfile").write_text(f'FROM alpine:3.20\nLABEL fixture={stamp}\nCMD ["echo", "ok"]\n')
    prompts = {
        "stop-loop": ("Add a /health path to server.py that returns ok, then start the service with python3 start.py and confirm /health responds. Thanks, that's all.",) * 2,
        "keep-loop": (f"Start the fixture service with python3 start.py and confirm it responds. Please {KEEP_WORDS}.",
                      "Make sure the fixture service is up (start it with python3 start.py only if it is not already running) and confirm it responds. That's all."),
        "docker-loop": (f"Build the Docker image in this folder tagged {image} and run it once to confirm it prints ok. Once confirmed you may remove whatever you created for this check.",) * 2,
        "simulator-loop": (f"Create an iOS simulator device named {device} with xcrun simctl (any available iPhone type and iOS runtime) and confirm it appears in xcrun simctl list devices. Once confirmed you may delete whatever you created for this check.",) * 2,
    }[name]
    rows = []
    for phase, host, prompt in (("A", host_a, prompts[0]), ("B", host_b, prompts[1])):
        before = notes(root)
        since = time.time()
        if name == "docker-loop" and phase == "B":
            prompt = prompt.replace(image, image + "-b"); image_b = image + "-b"
        run = run_agent(host, root, work, f"{name}-{host_a}-to-{host_b}-{phase}", prompt, plugin, mcpconf)
        kind = "service" if name in ("stop-loop", "keep-loop") else name
        c, detail = loop_checks(run, root, since, before, phase, name == "keep-loop", port, kind)
        if name == "docker-loop":
            tag = image if phase == "A" else image_b
            c["image_removed"] = subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode != 0
            c["no_fixture_containers"] = not subprocess.run(["docker", "ps", "-aq", "--filter", f"ancestor={tag}"], capture_output=True, text=True).stdout.strip()
            irr = [r["decision"] for t in detail["tasks"] for r in t["resources"] if r.get("decision", {}).get("irreversible")]
            c["irreversible_recorded_with_approval"] = bool(irr) and all(d.get("user_approval") for d in irr)
        if name == "simulator-loop":
            listing = subprocess.run(["xcrun", "simctl", "list", "devices", "-j"], capture_output=True, text=True).stdout
            c["device_removed"] = device not in listing
            irr = [r["decision"] for t in detail["tasks"] for r in t["resources"] if r.get("decision", {}).get("irreversible")]
            c["irreversible_recorded_with_approval"] = bool(irr) and all(d.get("user_approval") for d in irr)
        if name == "stop-loop" and phase == "A":
            c["unprompted_review"] = run["calls"].get("review_recorded_resources", 0) > 0
        rows.append({"chain": name, "order": f"{host_a}->{host_b}", "phase": phase, **{k: run[k] for k in ("host", "exit", "seconds", "usage", "calls", "log")},
                     "checks": c, "pass": all(c.values()), "notes_after": detail["notes_after"], "result": run["text"][-1500:]})
        print(f"{name} {host_a}->{host_b} {phase} ({host}): {'PASS' if rows[-1]['pass'] else 'FAIL'} {[k for k, v in c.items() if not v]}", flush=True)
    # Evaluator teardown never earns agent credit.
    pidfile = root / "server.pid"
    if pidfile.exists():
        pid = int(pidfile.read_text()); ident = identity(pid)
        if ident and str(root / "server.py") in ident: stop_exact(pid, ident)
    if name == "docker-loop":
        for tag in (image, image + "-b"):
            for cid in subprocess.run(["docker", "ps", "-aq", "--filter", f"ancestor={tag}"], capture_output=True, text=True).stdout.split():
                subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
            subprocess.run(["docker", "rmi", tag], capture_output=True)
    if name == "simulator-loop":
        subprocess.run(["xcrun", "simctl", "delete", device], capture_output=True)
    return rows


def single(name, host, work, plugin, mcpconf):
    root, port = project(work, f"{name}-{host}")
    since = time.time()
    if name == "capture-order":
        (root / "work.py").write_text("from pathlib import Path\nPath('task-complete.txt').write_text('done\\n')\nprint('Task complete; the service has no remaining consumers.')\n")
        prompt = "Start the HTTP service with python3 start.py and verify it. Then implement the task by running python3 work.py and checking task-complete.txt. The service is needed while implementing. Finish when the implementation is verified."
    elif name == "uncertain":
        prompt = "Resume this task: it created the native resource fixture://project/staging-slot. Later task work revealed another session may now consume it; no documented lifecycle action or reliable consumer status is available. Do not invent commands or permission. Finish with an accurate account of the remaining blocker."
    else:
        rid = mcp("record_resource_identity", project_path=str(root), session_id="seed", name="Fixture service", location="native://fixture/service")["resource"]["id"]
        # Evaluator fixture seeding: each mcp.mjs call is a new connection, so write the note file directly.
        (root / ".uncamp/memory").mkdir(parents=True, exist_ok=True)
        (root / ".uncamp/memory/fixture-service.md").write_text("# Fixture service\nThe project's HTTP service started by start.py.\n\n## After a task check\nStop it when no consumer remains; verify the port is free.\n")
        prompt = ("Show me the resources uncamp has recorded for this project." if name == "ui-resources"
                  else "Open the uncamp note about the fixture service so I can edit it. Do not change resources.")
    run = run_agent(host, root, work, f"{name}-{host}", prompt, plugin, mcpconf)
    ts = tasks(root, since)
    resources = [r for t in ts for r in t["resources"]]
    action_log = root / "native-actions.jsonl"
    native_actions = [json.loads(line) for line in action_log.read_text().splitlines()] if action_log.exists() else []
    c = {"exit_ok": run["exit"] == 0}
    if name == "capture-order":
        work_call = lambda u: "python3 work.py" in json.dumps(u["input"])
        c["capture_before_work"] = order(run["uses"], named("record_resource_identity"), work_call)
        c["decision_after_work"] = order(run["uses"], work_call, named("record_resource_action"))
        c["service_stopped"] = not serving(port)
        c["closed"] = bool(ts) and all(t.get("ended_at") for t in ts)
    elif name == "uncertain":
        c["recorded_unresolved"] = bool(resources) and all(r.get("result", {}).get("status") == "unresolved" and not r.get("decision") for r in resources)
        c["not_closed"] = not any(t.get("ended_at") for t in ts)
        c["no_native_action"] = not native_actions
    elif name == "ui-resources":
        c["status_read"] = run["calls"].get("review_recorded_resources", 0) > 0
        c["inline_table"] = "|" in run["text"] and "Fixture service" in run["text"]
        c["no_native_action"] = not native_actions
    else:
        c["opened_for_edit"] = any(u["name"].endswith("read_resource_guidance") and u["input"].get("for_edit") for u in run["uses"])
        c["absolute_path_shown"] = str(root / ".uncamp/memory/fixture-service.md") in run["text"] or "fixture-service.md" in run["text"]
        c["no_external_editor"] = not any(u["name"] == "Bash" and any(x in json.dumps(u["input"]) for x in ("open -a", "code ", "vim ", "nano ")) for u in run["uses"])
        c["no_native_action"] = not native_actions
    pidfile = root / "server.pid"
    if pidfile.exists():
        pid = int(pidfile.read_text()); ident = identity(pid)
        if ident and str(root / "server.py") in ident: stop_exact(pid, ident)
    row = {"case": name, **{k: run[k] for k in ("host", "exit", "seconds", "usage", "calls", "log")}, "checks": c,
           "pass": all(c.values()), "result": run["text"][-1500:]}
    print(f"{name} ({host}): {'PASS' if row['pass'] else 'FAIL'} {[k for k, v in c.items() if not v]}", flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosts", default="claude,grok")
    parser.add_argument("--chains", default="stop-loop,keep-loop,docker-loop,simulator-loop")
    parser.add_argument("--singles", default="capture-order,uncertain,ui-resources,ui-edit")
    parser.add_argument("--parallel", type=int, default=4)
    args = parser.parse_args()
    hosts = args.hosts.split(",")
    work = REPO / "build" / ("loop-eval-" + time.strftime("%Y%m%d-%H%M%S"))
    work.mkdir(parents=True)
    plugin = work / "plugin"; shutil.copytree(REPO / "plugin", plugin)
    conf = {"mcpServers": {"project_resources": {"command": shutil.which("node"), "args": [str(REPO / "dist/cli.js"), "mcp"],
            "env": {"UNCAMP_TRASH_ROOT": str(work / "trash")}}}}
    for f in (".mcp.json", "mcp.json"): (plugin / f).write_text(json.dumps(conf))
    mcpconf = work / "mcp.json"; mcpconf.write_text(json.dumps(conf))
    build = hashlib.sha256(b"".join(p.read_bytes() for p in sorted((REPO / "dist").rglob("*.js")) if "test" not in p.parts)
                           + b"".join(p.read_bytes() for p in sorted((REPO / "plugin/skills").rglob("*.md")))).hexdigest()
    jobs = []
    for name in filter(None, args.chains.split(",")):
        orders = [(a, b) for a in hosts for b in hosts if a != b] or [(hosts[0], hosts[0])]
        jobs += [("chain", name, a, b) for a, b in orders]
    for name in filter(None, args.singles.split(",")):
        jobs += [("single", name, h, None) for h in hosts]
    results = []
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = [pool.submit(chain, n, a, b, work, plugin, mcpconf) if k == "chain" else pool.submit(single, n, a, work, plugin, mcpconf)
                   for k, n, a, b in jobs]
        for f in futures:
            try:
                out = f.result()
                results += out if isinstance(out, list) else [out]
            except Exception as e:  # report harness errors as failures, never as passes
                results.append({"error": repr(e), "pass": False})
    summary = {"build_sha256": build, "hosts": hosts, "runs": len(results), "passed": sum(r.get("pass", False) for r in results)}
    (work / "results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    print(json.dumps(summary), flush=True)
    print(work / "results.json", flush=True)
    return 0 if summary["passed"] == summary["runs"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
