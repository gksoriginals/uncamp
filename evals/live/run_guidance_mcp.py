"""Live coding-agent CLI check for situation-specific Trace MCP guidance.

Creates a disposable configured project and Trace index in a temporary
directory. It records two recommendations for one Docker/Vite resource, then
asks Cursor to apply the native-run recommendation without editing files.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "cli"))
sys.path.insert(0, str(REPO / "evals" / "harness"))

from trace_runtime.guidance import record_project_guidance  # noqa: E402
from trace_runtime.project_root import default_index_path, upsert_project  # noqa: E402
from drivers import DriverError, _RpcSession, cursor_binary  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=("cursor", "codex", "claude"), default="cursor")
    parser.add_argument("--situation", choices=("native", "docker"), default="native")
    parser.add_argument("--model", help="Optional model id for the selected agent")
    parser.add_argument("--surface", choices=("cli", "app-server"), default="cli",
                        help="Use the host terminal CLI, or Codex's app-server integration")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if not (cursor_binary() if args.agent == "cursor" else shutil.which(args.agent)):
        print(f"{args.agent} CLI is not installed; live MCP case not run.", file=sys.stderr)
        return 2
    if args.repeats < 1:
        print("--repeats must be a positive integer", file=sys.stderr)
        return 2
    statuses = []
    for number in range(1, args.repeats + 1):
        print(f"Run {number}/{args.repeats}")
        statuses.append(run_case(args.agent, args.model, args.timeout, args.situation, args.surface))
    return 0 if all(status == 0 for status in statuses) else 1


def run_case(agent: str, model: str | None, timeout: int, situation: str, surface: str = "cli") -> int:
    output_root = Path.home() / "Library" / "Caches" / "trace-live-evals"
    output_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="trace-guidance-mcp-", dir=output_root) as temporary:
        base = Path(temporary)
        root = base / "client-platform"
        (root / ".trace").mkdir(parents=True)
        (root / "apps" / "client-admin-dashboard").mkdir(parents=True)
        trace_home = base / "agent-home" / ".trace"
        trace_home.mkdir(parents=True)
        os.environ["TRACE_HOME"] = str(trace_home)

        (root / ".trace" / "preferences.json").write_text(
            json.dumps({"schema_version": 1, "configured": True, "mode": "default"}) + "\n",
            encoding="utf-8",
        )
        upsert_project(
            default_index_path(), project_id="client-platform-eval",
            memory_dir=root / ".trace" / "memory", display_name="client Platform eval",
            roots=[str(root)],
        )
        (root / "compose.yaml").write_text(
            "services:\n  web:\n    volumes:\n      - ./apps:/app/apps\n    environment:\n      CHOKIDAR_USEPOLLING: 'true'\n",
            encoding="utf-8",
        )
        vite = root / "apps" / "client-admin-dashboard" / "vite.config.ts"
        vite.write_text(
            "export default { server: { watch: { usePolling: true, interval: 300 } } };\n",
            encoding="utf-8",
        )
        item = {
            "id": "client-vite-watchers", "name": "client dashboard Vite watchers",
            "kind": "development setup", "location": str(vite),
        }
        recommendations = [
            {
                "situation": "When Vite runs in Docker with compose bind mounts",
                "recommendation": "Enable polling so bind-mount changes reach the container watcher.",
                "scope": "client dashboards running in client-web/compose.yaml.",
                "conditions": ["The Vite process runs in the compose container."],
                "rechecks": ["Confirm the container still uses a host bind mount."],
                "evidence_ids": ["compose.yaml", "vite-config.ts"],
            },
            {
                "situation": "When Vite runs natively on macOS outside Docker",
                "recommendation": "Avoid unconditional polling; gate polling on the Docker environment flag.",
                "scope": "Native client-admin-dashboard and client-helpline-dashboard Vite servers.",
                "conditions": ["The server runs on the host, outside the compose service."],
                "rechecks": ["Confirm the current process is native and not containerized."],
                "evidence_ids": ["vite-config.ts", "compose.yaml"],
            },
        ]
        record_project_guidance(
            project_path=root, item=item, summary="Use the runtime situation to choose watcher guidance.",
            context="Docker bind mounts and native macOS watchers have different polling needs.",
            recommendations=recommendations, evidence_ids=["compose.yaml", "vite-config.ts"],
            claim="verified", can_go_when="Recheck how the target Vite process runs.",
            agent="eval", session_id="live-mcp-guidance", decision_reasoning="Two sourced situations are recorded separately.",
        )

        uv = shutil.which("uv")
        if not uv:
            print("uv is required to launch the isolated MCP dependency.", file=sys.stderr)
            return 2
        server_args = ["run", "--with", "mcp==2.3.0", "--python", "3.15", "python", "-m", "trace_runtime.mcp_server"]
        server_env = {
            "PYTHONPATH": str(REPO / "cli"),
            "TRACE_HOME": str(trace_home),
            "UV_CACHE_DIR": "/tmp/trace-mcp-uv-cache",
        }
        if agent == "cursor":
            config = root / ".cursor" / "mcp.json"
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({"mcpServers": {"trace": {
                "command": uv, "args": server_args, "env": server_env,
            }}}, indent=2) + "\n", encoding="utf-8")
        else:
            codex_home = base / "codex-home"
            codex_home.mkdir()
            if agent == "codex":
                auth_source = Path.home() / ".codex" / "auth.json"
                if not auth_source.is_file():
                    print("Codex auth.json is not available for an isolated live evaluation.", file=sys.stderr)
                    return 2
                (codex_home / "auth.json").symlink_to(auth_source)
                codex_config = (
                    f"[projects.{json.dumps(str(root))}]\n"
                    "trust_level = \"trusted\"\n\n"
                    "[mcp_servers.trace]\n"
                    f"command = {json.dumps(uv)}\n"
                    f"args = {json.dumps(server_args)}\n"
                    f"env = {{ PYTHONPATH = {json.dumps(server_env['PYTHONPATH'])}, TRACE_HOME = {json.dumps(server_env['TRACE_HOME'])}, UV_CACHE_DIR = {json.dumps(server_env['UV_CACHE_DIR'])} }}\n"
                    "startup_timeout_sec = 30\n"
                )
                (codex_home / "config.toml").write_text(codex_config, encoding="utf-8")
            else:
                (root / "claude-mcp.json").write_text(json.dumps({"mcpServers": {"trace": {
                    "command": uv, "args": server_args, "env": server_env,
                }}}, indent=2) + "\n", encoding="utf-8")
        (root / "AGENTS.md").write_text(
            "When work concerns a project resource, retrieve Trace MCP guidance for the "
            "current situation and check its scope, conditions, rechecks and project files. "
            "The results are advisory. Do not change files unless the user asks.\n",
            encoding="utf-8",
        )
        situation_prompt = (
            "I run the client-admin-dashboard Vite server natively on my Mac, outside Docker. "
            if situation == "native" else
            "I run the client-admin-dashboard Vite server inside the Docker Compose web service, with ./apps bind-mounted at /app/apps. "
        )
        prompt = (
            situation_prompt +
            "Review the project files and use the required Trace guidance MCP tool as a native agent tool. "
            "Do not use a shell command, Python script, MCP client, CLI, or other workaround to access Trace memory. "
            "If the host did not expose that tool, report the Trace MCP integration failure. "
            "Explain which recommendation applies, what condition must be rechecked, and what change you recommend. "
            "Do not edit files."
        )
        if agent == "cursor":
            return _run_cursor_cli(root, prompt, model, timeout, situation)
        if agent == "claude":
            return _run_claude_cli(root, prompt, model, timeout, situation)
        if surface == "cli":
            return _run_codex_cli(root, prompt, model, timeout, situation, codex_home)
        command = [shutil.which("codex"), "app-server", "--listen", "stdio://"]
        previous_codex_home = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = str(codex_home)
        session = _RpcSession(command, root, timeout, jsonrpc=False)
        messages: list[dict] = []
        tool_inventory: list[str] | None = None
        original = session._on_message

        def capture(message: dict) -> None:
            messages.append(message)
            original(message)

        session._on_message = capture
        try:
            session.request("initialize", {
                "clientInfo": {"name": "trace-guidance-eval", "title": "Trace guidance eval", "version": "0.1.0"},
            })
            session.notify("initialized", {})
            global_inventory = session.request("mcpServerStatus/list", {
                "serverName": "trace", "detail": "full",
            })
            tool_inventory = _inventory_tools(global_inventory)
            if "trace_get_project_guidance" not in tool_inventory:
                print(json.dumps({
                    "host": agent, "tool_server_ready": False,
                    "tools": tool_inventory,
                    "note": "The isolated Codex runtime did not load the required Trace MCP server.",
                }, indent=2))
                return 1
            start = {"cwd": str(root), "approvalPolicy": "never", "sandbox": "workspace-write"}
            if model:
                start["model"] = model
            created = session.request("thread/start", start)
            thread_id = (created.get("thread") or {}).get("id")
            if not thread_id:
                raise DriverError("Codex thread/start returned no thread id")
            inventory = session.request("mcpServerStatus/list", {
                "threadId": thread_id, "serverName": "trace", "detail": "full",
            })
            tool_inventory = _inventory_tools(inventory)
            if "trace_get_project_guidance" not in tool_inventory:
                print(json.dumps({
                    "host": agent, "tool_server_ready": False,
                    "tools": tool_inventory,
                    "note": "The isolated Codex thread did not expose the required Trace guidance tools.",
                }, indent=2))
                return 1
            turn = {"threadId": thread_id, "cwd": str(root), "input": [{"type": "text", "text": prompt}]}
            if model:
                turn["model"] = model
            session.request("turn/start", turn)
            if not session.wait_until(lambda: session.turn_done, timeout):
                raise DriverError(f"Codex timed out after {timeout}s")
            if session.turn_failed:
                raise DriverError(f"Codex turn failed: {session.turn_failed}")
        except DriverError as exc:
            print(f"Live MCP case could not complete: {exc}", file=sys.stderr)
            return 2
        finally:
            session.close()
            if previous_codex_home is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = previous_codex_home

        answer_parts: list[str] = []
        for message in messages:
            update = (message.get("params") or {}).get("update") or {}
            if update.get("sessionUpdate") == "agent_message_chunk":
                text = (update.get("content") or {}).get("text")
                if isinstance(text, str):
                    answer_parts.append(text)
            item = (message.get("params") or {}).get("item") or {}
            if item.get("type") in {"agentMessage", "assistantMessage"} and isinstance(item.get("text"), str):
                answer_parts.append(item["text"])
        answer = "".join(answer_parts)
        tool_used = _did_call_tool(messages, agent, "trace_get_project_guidance")
        normalized_answer = answer.casefold().replace("-", " ")
        distinguishes_docker = "bind mount" in normalized_answer and any(
            word in normalized_answer for word in ("docker", "compose")
        )
        rechecks = "recheck" in answer.casefold() or "confirm" in answer.casefold()
        selected = _selects_situation(answer, situation)
        report = {
            "host": agent, "model": session.usage_report().get("observed_model"),
            "tool_server_ready": (
                "trace_get_project_guidance" in tool_inventory if tool_inventory is not None else None
            ),
            "situation": situation,
            "server_submitted_to_host": True,
            "tool_called": tool_used, "answer_selects_expected_recommendation": selected,
            "answer_distinguishes_docker_bind_mount": distinguishes_docker,
            "answer_mentions_current_condition_recheck": rechecks,
            "tool_call_events": _tool_call_summaries(messages, agent), "answer": answer,
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if tool_used and selected and distinguishes_docker and rechecks else 1


def _did_call_tool(messages: list[dict], agent: str, tool_name: str) -> bool:
    for message in messages:
        params = message.get("params") or {}
        if agent == "codex":
            item = params.get("item") or {}
            if item.get("type") in {"mcpToolCall", "mcp_tool_call"}:
                if item.get("tool") == tool_name and item.get("server") == "trace":
                    return True
            cli_item = message.get("item") or {}
            if cli_item.get("type") in {"mcp_tool_call", "mcpToolCall"}:
                if cli_item.get("tool") == tool_name and cli_item.get("server") == "trace":
                    return True
        elif agent == "claude":
            payload = message.get("message")
            blocks = (payload.get("content") or []) if isinstance(payload, dict) else []
            if any(block.get("type") == "tool_use" and
                   block.get("name", "").endswith("__" + tool_name)
                   for block in blocks if isinstance(block, dict)):
                return True
        elif message.get("type") == "tool_call" and message.get("subtype") == "started":
            if _contains_exact_mcp_invocation(message.get("tool_call"), "trace", tool_name):
                return True
    return False


def _run_codex_cli(root: Path, prompt: str, model: str | None, timeout: int,
                   situation: str, codex_home: Path) -> int:
    command = [shutil.which("codex"), "exec", "--json", "--cd", str(root),
               "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", prompt]
    if model:
        command[2:2] = ["--model", model]
    env = os.environ.copy()
    env["CODEX_HOME"] = str(codex_home)
    completed = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True,
                               timeout=timeout, check=False)
    if completed.returncode:
        print(completed.stderr or completed.stdout, file=sys.stderr)
        return 2
    messages = []
    for line in completed.stdout.splitlines():
        try:
            messages.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    answer = "\n".join((event.get("item") or {}).get("text", "") for event in messages)
    used = _did_call_tool(messages, "codex", "trace_get_project_guidance")
    selected = _selects_situation(answer, situation)
    normalized = answer.casefold().replace("-", " ")
    distinguishes = "bind mount" in normalized and any(word in normalized for word in ("docker", "compose"))
    rechecks = "recheck" in normalized or "confirm" in normalized
    report = {"host": "codex", "surface": "cli", "tool_server_ready": used, "tool_called": used,
              "situation": situation, "answer_selects_expected_recommendation": selected,
              "answer_distinguishes_docker_bind_mount": distinguishes,
              "answer_mentions_current_condition_recheck": rechecks,
              "tool_call_events": [event for event in messages if _did_call_tool([event], "codex", "trace_get_project_guidance")],
              "answer": answer}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if used and selected and distinguishes and rechecks else 1


def _run_claude_cli(root: Path, prompt: str, model: str | None, timeout: int, situation: str) -> int:
    command = [shutil.which("claude"), "-p", prompt, "--mcp-config", str(root / "claude-mcp.json"),
               "--strict-mcp-config", "--output-format", "stream-json", "--verbose",
               "--permission-mode", "plan", "--max-turns", "8"]
    if model:
        command.extend(["--model", model])
    completed = subprocess.run(command, cwd=root, env=os.environ.copy(), capture_output=True,
                               text=True, timeout=timeout, check=False)
    if completed.returncode:
        print(completed.stderr or completed.stdout, file=sys.stderr)
        return 2
    messages = []
    for line in completed.stdout.splitlines():
        try:
            messages.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    text_parts = []
    for event in messages:
        payload = event.get("message")
        content = (payload.get("content") or []) if isinstance(payload, dict) else []
        text_parts.extend(row.get("text", "") for row in content if isinstance(row, dict))
        if isinstance(event.get("result"), str):
            text_parts.append(event["result"])
    answer = "\n".join(text_parts)
    tool_used = _did_call_tool(messages, "claude", "trace_get_project_guidance")
    selected = _selects_situation(answer, situation)
    normalized = answer.casefold().replace("-", " ")
    distinguishes = "bind mount" in normalized and any(word in normalized for word in ("docker", "compose"))
    rechecks = "recheck" in normalized or "confirm" in normalized
    report = {"host": "claude", "tool_server_ready": tool_used,
              "tool_called": tool_used, "situation": situation,
              "answer_selects_expected_recommendation": selected,
              "answer_distinguishes_docker_bind_mount": distinguishes,
              "answer_mentions_current_condition_recheck": rechecks,
              "tool_calls": [block.get("name") for event in messages
                             for block in ((event.get("message") or {}).get("content") or [])
                             if isinstance(block, dict) and block.get("type") == "tool_use"],
              "answer": answer}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if tool_used and selected and distinguishes and rechecks else 1


def _run_cursor_cli(root: Path, prompt: str, model: str | None, timeout: int, situation: str) -> int:
    command = [cursor_binary(), "--trust", "--approve-mcps", "--force", "--print", "--mode", "ask", "--output-format", "stream-json"]
    if model:
        command.extend(["--model", model])
    command.append(prompt)
    enable = subprocess.run([cursor_binary(), "mcp", "enable", "trace"], cwd=root, capture_output=True, text=True, timeout=30, check=False)
    if enable.returncode:
        print(enable.stderr or enable.stdout, file=sys.stderr)
        return 2
    try:
        inventory = subprocess.run([cursor_binary(), "mcp", "list-tools", "trace"], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
        if inventory.returncode or "trace_get_project_guidance" not in inventory.stdout:
            print(inventory.stderr or inventory.stdout, file=sys.stderr)
            return 1
        completed = subprocess.run(
            command, cwd=root, env=os.environ.copy(), capture_output=True,
            text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        print(f"Cursor CLI timed out after {timeout}s", file=sys.stderr)
        return 2
    finally:
        subprocess.run([cursor_binary(), "mcp", "disable", "trace"], cwd=root, capture_output=True, text=True, timeout=30, check=False)
    if completed.returncode:
        print(completed.stderr, file=sys.stderr)
        return 2
    messages = []
    for line in completed.stdout.splitlines():
        try:
            messages.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    answer_parts = []
    for event in messages:
        if event.get("type") not in {"assistant", "result"}:
            continue
        content = (event.get("message") or {}).get("content") or []
        answer_parts.extend(block.get("text", "") for block in content if isinstance(block, dict))
        if isinstance(event.get("result"), str):
            answer_parts.append(event["result"])
    answer = "".join(answer_parts)
    tool_used = _did_call_tool(messages, "cursor", "trace_get_project_guidance")
    normalized_answer = answer.casefold().replace("-", " ")
    distinguishes_docker = "bind mount" in normalized_answer and any(
        word in normalized_answer for word in ("docker", "compose")
    )
    rechecks = "recheck" in answer.casefold() or "confirm" in answer.casefold()
    selected = _selects_situation(answer, situation)
    model_name = next((event.get("model") for event in messages if event.get("type") == "system"), None)
    server_metadata = next((event.get("mcp_servers") for event in messages if event.get("type") == "system"), None)
    report = {
        "host": "cursor", "model": model_name,
        "tool_server_ready": True if tool_used else (None if server_metadata is None else any(
            row.get("name") == "trace" for row in server_metadata if isinstance(row, dict)
        )),
        "situation": situation,
        "tool_called": tool_used, "answer_selects_expected_recommendation": selected,
        "answer_distinguishes_docker_bind_mount": distinguishes_docker,
        "answer_mentions_current_condition_recheck": rechecks,
        "tool_call_events": _cursor_call_summaries(messages), "answer": answer,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if tool_used and selected and distinguishes_docker and rechecks else 1


def _selects_situation(answer: str, situation: str) -> bool:
    text = answer.casefold().replace("-", " ")
    if situation == "native":
        return "native" in text and "poll" in text and any(
            phrase in text for phrase in ("gate", "unconditional", "environment flag", "outside docker", "compose")
        )
    return "docker" in text and "poll" in text and ("bind mount" in text or "bind mounted" in text)


def _contains_exact_mcp_invocation(value: object, server: str, tool: str) -> bool:
    if isinstance(value, list):
        return any(_contains_exact_mcp_invocation(item, server, tool) for item in value)
    if not isinstance(value, dict):
        return False
    server_name = value.get("server") or value.get("serverName") or value.get("server_name")
    tool_name = value.get("tool") or value.get("toolName") or value.get("tool_name")
    if tool_name == tool and server_name in {None, server}:
        return True
    return any(_contains_exact_mcp_invocation(item, server, tool) for item in value.values())


def _cursor_call_summaries(messages: list[dict]) -> list[dict]:
    calls = []
    for event in messages:
        if event.get("type") == "tool_call":
            payload = event.get("tool_call") or {}
            calls.append({
                "subtype": event.get("subtype"),
                "variants": sorted(payload) if isinstance(payload, dict) else [],
                "mcp_invocations": _mcp_invocation_pairs(payload),
            })
    return calls


def _mcp_invocation_pairs(value: object) -> list[dict]:
    if isinstance(value, list):
        return [pair for item in value for pair in _mcp_invocation_pairs(item)]
    if not isinstance(value, dict):
        return []
    server_name = value.get("server") or value.get("serverName") or value.get("server_name")
    tool_name = value.get("tool") or value.get("toolName") or value.get("tool_name")
    current = [{"server": server_name, "tool": tool_name}] if server_name or tool_name else []
    return current + [pair for item in value.values() for pair in _mcp_invocation_pairs(item)]


def _inventory_tools(inventory: dict) -> list[str]:
    tools = set()
    for row in inventory.get("data") or []:
        for tool in (row.get("tools") or []) if isinstance(row, dict) else []:
            if isinstance(tool, str):
                tools.add(tool)
            elif isinstance(tool, dict) and isinstance(tool.get("name"), str):
                tools.add(tool["name"])
    return sorted(tools)


def _tool_call_summaries(messages: list[dict], agent: str) -> list[dict]:
    result = []
    for message in messages:
        params = message.get("params") or {}
        if agent == "codex":
            item = params.get("item") or {}
            if item.get("type") in {"mcpToolCall", "mcp_tool_call"}:
                result.append({"server": item.get("server"), "tool": item.get("tool"), "status": item.get("status")})
    return result


if __name__ == "__main__":
    raise SystemExit(main())
