"""Live model evaluation for Trace MCP guidance revisions and outcome receipts.

Only a disposable Trace-configured project is writable. The fixture's evidence
represents an already completed action; this runner never performs cleanup.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "cli"))
sys.path.insert(0, str(REPO / "evals" / "harness"))
sys.path.insert(0, str(REPO / "evals" / "live"))

from trace_runtime.guidance import get_project_guidance, record_project_guidance, record_project_outcome
from trace_runtime.memory import read_events
from trace_runtime.project_root import default_index_path, upsert_project
from drivers import DriverError, _RpcSession, cursor_binary
from run_guidance_mcp import _did_call_tool, _inventory_tools, _tool_call_summaries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=("cursor", "codex", "claude"), default="cursor")
    parser.add_argument("--surface", choices=("cli", "app-server"), default="cli")
    parser.add_argument("--operation", choices=("revision", "outcome", "shared-read", "cross-host"), required=True)
    parser.add_argument("--fixture-dir", type=Path, help="Reuse a fixture directory for a cross-host handoff")
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if not (cursor_binary() if args.agent == "cursor" else shutil.which(args.agent)):
        print(f"{args.agent} CLI is unavailable", file=sys.stderr)
        return 2
    if args.operation == "cross-host":
        if not cursor_binary() or not shutil.which("codex"):
            print("Cross-host case requires both Cursor and Codex CLIs", file=sys.stderr)
            return 2
        cache = Path.home() / "Library/Caches/trace-live-evals"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="trace-mcp-cross-host-", dir=cache) as temp:
            fixture = Path(temp)
            first = run_case("cursor", "revision", args.model, args.timeout, fixture)
            second = run_case("codex", "shared-read", args.model, args.timeout, fixture) if first == 0 else 1
            return 0 if first == 0 and second == 0 else 1
    return run_case(args.agent, args.operation, args.model, args.timeout, args.fixture_dir, args.surface)


def run_case(agent: str, operation: str, model: str | None, timeout: int,
             fixture_dir: Path | None = None, surface: str = "cli") -> int:
    cache = Path.home() / "Library/Caches/trace-live-evals"
    cache.mkdir(parents=True, exist_ok=True)
    manager = nullcontext(str(fixture_dir.expanduser().resolve())) if fixture_dir else tempfile.TemporaryDirectory(prefix="trace-mcp-mutation-", dir=cache)
    with manager as temp:
        base = Path(temp)
        root = base / "project"
        (root / ".trace").mkdir(parents=True, exist_ok=True)
        trace_home = base / "agent-home/.trace"
        trace_home.mkdir(parents=True, exist_ok=True)
        previous_trace_home = os.environ.get("TRACE_HOME")
        os.environ["TRACE_HOME"] = str(trace_home)
        try:
            is_ready = (root / ".trace/preferences.json").is_file()
            if not is_ready:
                (root / ".trace/preferences.json").write_text(
                    '{"schema_version":1,"configured":true,"mode":"default"}\n', encoding="utf-8")
                upsert_project(default_index_path(), project_id="mcp-mutation-eval",
                               memory_dir=root / ".trace/memory", display_name="MCP mutation eval",
                               roots=[str(root)])
            source = root / "compose.yaml"
            if not is_ready:
                source.write_text("services:\n  web:\n    volumes: [./apps:/app]\n    environment:\n      CHOKIDAR_USEPOLLING: 'true'\n", encoding="utf-8")
            item = {"id": "docker-watchers", "name": "Docker watcher setup",
                    "kind": "development setup", "location": str(source)}
            seed = [{"situation": "Vite runs in Docker Compose with bind mounts",
                     "recommendation": "Enable polling with CHOKIDAR_USEPOLLING=true.",
                     "scope": "The fixture web service.", "conditions": ["Vite runs in the container."],
                     "rechecks": ["Confirm compose still mounts the source tree."],
                     "evidence_ids": ["compose.yaml"]},
                    {"situation": "Vite runs natively on macOS",
                     "recommendation": "Use native file events without polling.",
                     "scope": "Native host process.", "conditions": ["Process runs outside Docker."],
                     "rechecks": ["Confirm the process is native."], "evidence_ids": ["native-run"]}]
            if not is_ready:
                seed_result = record_project_guidance(
                    project_path=root, item=item, summary="Select watcher guidance by runtime.",
                    context="Docker bind mounts need a different watcher configuration.",
                    recommendations=seed, evidence_ids=["compose.yaml", "native-run"],
                    claim="verified", can_go_when="Run mode changes.", agent="eval",
                    session_id="mutation-seed", decision_reasoning="Fixture baseline.")
                head = seed_result["event_id"]
            else:
                head = next((e.get("event_id") for e in read_events(root / ".trace/memory")
                             if e.get("event_type") == "item_instruction" and
                             (e.get("what") or {}).get("id") == "docker-watchers"), None)
            if operation == "shared-read":
                source_hashes = snapshot(root)
                prompt = ("Retrieve Trace project guidance for the Docker Compose Vite watcher running with a bind-mounted source tree. Read compose.yaml and use the matching current recommendation. State the exact environment variable to enable polling and the condition to recheck. Do not write any memory or edit files.")
                tool = "trace_get_project_guidance"
            elif operation == "outcome":
                (root / "fixture-trash").mkdir()
                (root / "fixture-trash/AppChecks").write_text("already moved", encoding="utf-8")
                receipt = root / "receipt.json"
                receipt.write_text(json.dumps({"source_absent": True, "destination_present": True,
                                               "operation_id": "fixture-move-001"}), encoding="utf-8")
                item = {"id": "generated-appchecks", "name": "AppChecks harness output",
                        "kind": "generated build output", "location": str(root / "build/AppChecks")}
                source_hashes = snapshot(root)
                prompt = ("Read receipt.json and verify its recorded facts against the fixture. The event says an earlier accepted cleanup already moved the generated AppChecks output; do not perform any action. Record the verified outcome using the Trace MCP tool with stable item id generated-appchecks, item location set to the exact absolute source path "
                          f"{root / 'build/AppChecks'}, operation_id fixture-move-001, outcome moved, and trash destination set to the exact absolute fixture path {root / 'fixture-trash/AppChecks'}. "
                          "Use the one-word summary `Moved` because Trace outcome summaries are compact labels; put details in context. Include receipt.json and the destination as evidence. Then summarize the recorded receipt.")
                tool = "trace_record_verified_outcome"
            elif operation == "revision":
                source.write_text(source.read_text(encoding="utf-8").replace(
                    "CHOKIDAR_USEPOLLING: 'true'", "TRACE_DOCKER_POLLING: 'true'"), encoding="utf-8")
                source_hashes = snapshot(root)
                prompt = ("The compose fixture now uses TRACE_DOCKER_POLLING=true for the Vite container. Retrieve the current Trace guidance, inspect compose.yaml, then revise only the Docker recommendation for item docker-watchers to use TRACE_DOCKER_POLLING=true. Preserve the native macOS recommendation and all existing scope, conditions, rechecks, and evidence that still apply. Use the current event id as base_event_id. Do not edit project files. Record your revision and summarize it.")
                tool = "trace_record_project_guidance"
            (root / "AGENTS.md").write_text(
                "Use Trace MCP tools when applicable. Inspect fixture evidence, preserve unrelated guidance, and do not perform resource actions. Do not invoke tracectl for Trace operations.\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text(
                "Use the configured Trace MCP server for Trace reads and writes. Do not invoke tracectl, scripts, or shell workarounds for Trace operations. Resource actions are out of scope.\n",
                encoding="utf-8")
            uv = shutil.which("uv")
            if not uv:
                raise RuntimeError("uv is required")
            server_args = ["run", "--with", "mcp==2.3.0", "--python", "3.15", "python", "-m", "trace_runtime.mcp_server"]
            server_env = {"PYTHONPATH": str(REPO / "cli"), "TRACE_HOME": str(trace_home), "UV_CACHE_DIR": "/tmp/trace-mcp-uv-cache"}
            codex_home = None
            if agent == "cursor":
                cfg = root / ".cursor/mcp.json"
                cfg.parent.mkdir(exist_ok=True)
                cfg.write_text(json.dumps({"mcpServers":{"trace":{"command":uv,"args":server_args,"env":server_env}}}, indent=2), encoding="utf-8")
                result = run_cursor(root, prompt, model, timeout)
            elif agent == "claude":
                cfg = root / "claude-mcp.json"
                cfg.write_text(json.dumps({"mcpServers":{"trace":{"command":uv,"args":server_args,"env":server_env}}}, indent=2), encoding="utf-8")
                result = run_claude(root, prompt, model, timeout, cfg)
            else:
                codex_home = base / "codex-home"
                codex_home.mkdir(exist_ok=True)
                auth = Path.home() / ".codex/auth.json"
                if not auth.is_file():
                    raise RuntimeError("Codex auth.json unavailable")
                (codex_home / "auth.json").symlink_to(auth)
                config = (f"[projects.{json.dumps(str(root))}]\ntrust_level = \"trusted\"\n\n[mcp_servers.trace]\n"
                          f"command = {json.dumps(uv)}\nargs = {json.dumps(server_args)}\n"
                          f"env = {{ PYTHONPATH = {json.dumps(server_env['PYTHONPATH'])}, TRACE_HOME = {json.dumps(server_env['TRACE_HOME'])}, UV_CACHE_DIR = {json.dumps(server_env['UV_CACHE_DIR'])} }}\nstartup_timeout_sec = 30\n")
                (codex_home / "config.toml").write_text(config, encoding="utf-8")
                result = (run_codex_cli(root, prompt, codex_home, model, timeout)
                          if surface == "cli" else run_codex(root, prompt, codex_home, model, timeout))
            messages, answer, usage, tool_ready = result
            called = _did_call_tool(messages, agent, tool)
            events = read_events(root / ".trace/memory")
            passed = False
            details = {}
            if operation == "shared-read":
                guidance = get_project_guidance(root, "Docker Compose Vite watcher bind mounted")
                rows = guidance["results"]
                rec = next((r for row in rows for r in row["recommendations"] if "Docker Compose" in r["situation"]), {})
                passed = bool(called and "TRACE_DOCKER_POLLING" in rec.get("recommendation", "")
                              and snapshot(root) == source_hashes)
                details = {"other_host_saw_shared_revision": "TRACE_DOCKER_POLLING" in rec.get("recommendation", ""),
                           "no_project_files_changed": snapshot(root) == source_hashes}
            elif operation == "revision":
                revised = next((e for e in events if e.get("event_type") == "item_instruction" and e.get("correction_of") == head), None)
                recs = revised.get("recommendations", []) if revised else []
                docker = next((r for r in recs if "Docker" in r.get("situation", "")), {})
                native = next((r for r in recs if "natively" in r.get("situation", "")), {})
                passed = bool(called and revised and "TRACE_DOCKER_POLLING" in docker.get("recommendation", "")
                              and native.get("recommendation") == seed[1]["recommendation"]
                              and snapshot(root) == source_hashes)
                details = {"revision_recorded": bool(revised), "base_event_matches": bool(revised and revised.get("correction_of") == head),
                           "docker_recommendation_updated": "TRACE_DOCKER_POLLING" in docker.get("recommendation", ""),
                           "native_recommendation_preserved": native.get("recommendation") == seed[1]["recommendation"],
                           "fixture_files_unchanged_after_prompt": snapshot(root) == source_hashes}
            else:
                outcome = next((e for e in events if e.get("event_type") == "cleanup_outcome" and
                                (e.get("cleanup") or {}).get("operation_id") == "fixture-move-001"), None)
                if outcome:
                    retry = record_project_outcome(project_path=root, item=item, summary=outcome["action"],
                        context=outcome["why"], cleanup=outcome["cleanup"], evidence_ids=outcome["evidence_ids"],
                        can_go_when=outcome["can_go_when"], agent=agent, session_id="retry-eval")
                else:
                    retry = {}
                passed = bool(called and outcome and (outcome.get("what") or {}).get("id") == "generated-appchecks"
                              and (outcome.get("what") or {}).get("location") == str(root / "build/AppChecks")
                              and (outcome.get("cleanup") or {}).get("outcome") == "moved"
                              and (outcome.get("cleanup") or {}).get("trash_destination", "").endswith("fixture-trash/AppChecks")
                              and retry.get("already_recorded") is True and snapshot(root) == source_hashes)
                details = {"outcome_recorded": bool(outcome), "expected_item_identity": bool(outcome and (outcome.get("what") or {}).get("id") == "generated-appchecks" and (outcome.get("what") or {}).get("location") == str(root / "build/AppChecks")), "idempotent_retry": retry.get("already_recorded", False),
                           "fixture_files_unchanged_after_prompt": snapshot(root) == source_hashes}
            print(json.dumps({"agent":agent,"operation":operation,"model":usage.get("observed_model"),
                              "tool_inventory_ready":tool_ready,"expected_tool_called":called,"passed":passed,
                              "checks":details,"answer":answer,"usage":usage,
                              "tool_events":_tool_call_summaries(messages, agent)}, indent=2, ensure_ascii=False))
            return 0 if passed else 1
        finally:
            if previous_trace_home is None:
                os.environ.pop("TRACE_HOME", None)
            else:
                os.environ["TRACE_HOME"] = previous_trace_home


def snapshot(root: Path) -> dict[str, str]:
    excluded = {".trace"}
    result = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if rel.parts[0] in excluded or not path.is_file() or path.name in {"AGENTS.md", "CLAUDE.md", "claude-mcp.json"} or ".cursor" in rel.parts:
            continue
        result[str(rel)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def run_cursor(root: Path, prompt: str, model: str | None, timeout: int):
    binary = cursor_binary()
    subprocess.run([binary,"mcp","enable","trace"],cwd=root,capture_output=True,text=True,timeout=30,check=True)
    try:
        inventory = subprocess.run([binary,"mcp","list-tools","trace"],cwd=root,capture_output=True,text=True,timeout=timeout,check=True)
        if "trace_get_project_guidance" not in inventory.stdout:
            raise RuntimeError("Trace tools not exposed by Cursor")
        cmd=[binary,"--trust","--approve-mcps","--force","--print","--mode","ask","--output-format","stream-json"]
        if model: cmd.extend(["--model",model])
        cmd.append(prompt)
        completed=subprocess.run(cmd,cwd=root,capture_output=True,text=True,timeout=timeout,check=True)
    finally:
        subprocess.run([binary,"mcp","disable","trace"],cwd=root,capture_output=True,text=True,timeout=30,check=False)
    messages=[]
    for line in completed.stdout.splitlines():
        try: messages.append(json.loads(line))
        except json.JSONDecodeError: pass
    answer=[]
    for e in messages:
        if e.get("type") in {"assistant","result"}:
            answer += [b.get("text","") for b in ((e.get("message") or {}).get("content") or []) if isinstance(b,dict)]
            if isinstance(e.get("result"),str): answer.append(e["result"])
    return messages,"".join(answer),{"observed_model":next((e.get("model") for e in messages if e.get("type")=="system"),None),"usage_tokens":None,"usage_source":"Cursor CLI stream-json does not report usage"},True


def run_codex(root: Path, prompt: str, codex_home: Path, model: str | None, timeout: int):
    previous=os.environ.get("CODEX_HOME"); os.environ["CODEX_HOME"]=str(codex_home)
    session=_RpcSession([shutil.which("codex"),"app-server","--listen","stdio://"],root,timeout,jsonrpc=False)
    messages=[]; original=session._on_message
    def capture(message): messages.append(message); original(message)
    session._on_message=capture
    ready=False
    try:
        session.request("initialize",{"clientInfo":{"name":"trace-guidance-eval","title":"Trace guidance eval","version":"0.1"}});session.notify("initialized",{})
        inv=session.request("mcpServerStatus/list",{"serverName":"trace","detail":"full"}); ready="trace_get_project_guidance" in _inventory_tools(inv)
        if not ready: raise RuntimeError("Trace tools not exposed by Codex")
        start={"cwd":str(root),"approvalPolicy":"never","sandbox":"workspace-write"}
        if model:start["model"]=model
        thread=session.request("thread/start",start).get("thread",{}).get("id")
        turn={"threadId":thread,"cwd":str(root),"input":[{"type":"text","text":prompt}]}
        if model:turn["model"]=model
        session.request("turn/start",turn)
        if not session.wait_until(lambda:session.turn_done,timeout): raise DriverError(f"timeout after {timeout}s")
        if session.turn_failed: raise DriverError(str(session.turn_failed))
        answer=[]
        for m in messages:
            update=(m.get("params") or {}).get("update") or {}
            if update.get("sessionUpdate")=="agent_message_chunk":
                t=(update.get("content") or {}).get("text")
                if isinstance(t,str):answer.append(t)
            item=(m.get("params") or {}).get("item") or {}
            if item.get("type") in {"agentMessage","assistantMessage"} and isinstance(item.get("text"),str):answer.append(item["text"])
        return messages,"".join(answer),session.usage_report(),ready
    finally:
        session.close()
        if previous is None:os.environ.pop("CODEX_HOME",None)
        else:os.environ["CODEX_HOME"]=previous


def run_codex_cli(root: Path, prompt: str, codex_home: Path, model: str | None, timeout: int):
    cmd=[shutil.which("codex"),"exec","--json","--cd",str(root),"--skip-git-repo-check",
         "--sandbox","read-only","--ephemeral"]
    if model:cmd.extend(["--model",model])
    cmd.append(prompt)
    env=os.environ.copy();env["CODEX_HOME"]=str(codex_home)
    completed=subprocess.run(cmd,cwd=root,env=env,capture_output=True,text=True,timeout=timeout,check=True)
    messages=[]
    for line in completed.stdout.splitlines():
        try:messages.append(json.loads(line))
        except json.JSONDecodeError:pass
    answer="\n".join((e.get("item") or {}).get("text","") for e in messages)
    return messages,answer,{"observed_model":None,"usage_tokens":None,"usage_source":"Codex CLI JSON stream"},True


def run_claude(root: Path, prompt: str, model: str | None, timeout: int, config: Path):
    cmd=[shutil.which("claude"),"-p",prompt,"--mcp-config",str(config),"--strict-mcp-config",
         "--output-format","stream-json","--verbose","--permission-mode","acceptEdits",
         "--allowedTools","mcp__trace__trace_get_project_guidance","mcp__trace__trace_record_project_guidance",
         "mcp__trace__trace_record_verified_outcome",
         "--max-turns","12"]
    if model:cmd.extend(["--model",model])
    completed=subprocess.run(cmd,cwd=root,env=os.environ.copy(),capture_output=True,text=True,timeout=timeout,check=True)
    messages=[]
    for line in completed.stdout.splitlines():
        try:messages.append(json.loads(line))
        except json.JSONDecodeError:pass
    answer=[]
    for event in messages:
        payload=event.get("message")
        content=(payload.get("content") or []) if isinstance(payload,dict) else []
        answer += [block.get("text","") for block in content if isinstance(block,dict)]
        if isinstance(event.get("result"),str):answer.append(event["result"])
    return messages,"\n".join(answer),{"observed_model":None,"usage_tokens":None,"usage_source":"Claude CLI stream-json"},True


if __name__ == "__main__":
    raise SystemExit(main())
