"""Drive a real multi-turn session through each agent's own CLI.

Claude keeps one process alive for the whole session (stream-json input), like an open terminal.
Codex runs one long-lived `codex app-server` (the JSON-RPC server behind its interactive clients) with
one thread and a `turn/start` per user turn, so command sessions it starts survive between turns the way
they do in the Codex app or TUI. Cursor runs its interactive client in a detached tmux pane driven by
send-keys, because `cursor-agent -p` keeps a turn open until every background command it started has
exited (the old per-turn `-p` driver stays available with UNCAMP_E2E_CURSOR_PRINT=1). Raw events go to a
log file and are never printed.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

MODELS = {"codex": "gpt-6-luna", "claude": "sonnet", "cursor": "composer-2.5"}
TURN_TIMEOUT = 600
# Cursor's CLI may switch itself to a different agent host at interactive startup; pin a versioned
# cursor-agent binary when UNCAMP_E2E_CURSOR_BIN is set so every run uses the same client.
CURSOR_BIN = os.environ.get("UNCAMP_E2E_CURSOR_BIN", "cursor-agent")
IDLE_TIMEOUT = 240  # no output at all for this long means the turn stalled
EXIT_GRACE = 30  # after a turn's result event, how long the CLI gets to exit by itself


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("UNCAMP_")}
    venv_bin = os.environ.get("UNCAMP_E2E_VENV_BIN")  # a user working in a project has its virtualenv active
    if venv_bin:
        env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
        env["VIRTUAL_ENV"] = str(Path(venv_bin).parent)
    return env


def _read_events(path: Path) -> list[dict]:
    events = []
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def _session_id(events: list[dict]) -> str | None:
    for event in events:
        for key in ("thread_id", "session_id", "chatId"):
            if isinstance(event.get(key), str) and event[key]:
                return event[key]
    return None


def _command(host: str, prompt: str, session: str | None, project: Path, model: str) -> list[str]:
    if host == "cursor":
        command = [CURSOR_BIN, "-p", "--output-format", "stream-json", "--model", model,
                   "--force", "--trust", "--approve-mcps", "--workspace", str(project)]
        if session:
            command += ["--resume", session]
        return command + [prompt]
    raise ValueError(host)


def _count_results(log: Path, offset: int) -> int:
    try:
        with log.open("rb") as handle:
            handle.seek(offset)
            return handle.read().count(b'"type":"result"')
    except OSError:
        return 0


def _cursor_turn(prompt: str, session: str | None, project: Path, log: Path, model: str, tracked: list[int]) -> str:
    """Run one cursor-agent turn. Returns "", or a short note when the turn stalled or would not exit."""
    offset = log.stat().st_size if log.exists() else 0
    with log.open("a") as out:
        proc = subprocess.Popen(_command("cursor", prompt, session, project, model), cwd=project, env=_env(),
                                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    tracked.append(proc.pid)
    started = last_activity = time.time()
    size = offset
    result_at = None
    note = ""
    while proc.poll() is None:
        time.sleep(1)
        now = time.time()
        current = log.stat().st_size
        if current != size:
            size, last_activity = current, now
        if result_at is None and _count_results(log, offset):
            result_at = now
        if result_at is not None and now - result_at > EXIT_GRACE:
            note = "cli did not exit after its result; terminated"
        elif result_at is None and now - last_activity > IDLE_TIMEOUT:
            note = f"stalled: no output for {IDLE_TIMEOUT}s"
        elif now - started > TURN_TIMEOUT:
            note = f"turn timeout after {TURN_TIMEOUT}s"
        if note:
            proc.terminate()  # only the CLI process; what the agent started is judged afterwards
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            break
    if not note and proc.returncode:
        note = f"exit {proc.returncode}"
    return note


def run_cursor(project: Path, turns: list[str], log: Path, model: str, tracked: list[int]) -> dict:
    session = None
    errors = []
    for prompt in turns:
        start = len(_read_events(log))
        note = _cursor_turn(prompt, session, project, log, model, tracked)
        if note.startswith("stalled"):
            # A stalled model stream is a host/API fault, not agent behaviour: retry the same turn once.
            errors.append(note + "; retried once")
            session = session or _session_id(_read_events(log)[start:])
            note = _cursor_turn(prompt, session, project, log, model, tracked)
        if note:
            errors.append(note)
        session = session or _session_id(_read_events(log)[start:])
        if not session:
            errors.append("no session id")
            break
    return {"session": session, "errors": errors}


def asks_user(text: str | None) -> bool:
    """The agent's last reply puts a question to the user (a question mark near the end)."""
    return bool(text) and "?" in text.strip()[-400:]


def _last_reply(host: str, log: Path, tui=None) -> str:
    """Text of the agent's last message in this session's log (Cursor: its own transcript)."""
    text = ""
    if host == "cursor" and tui is not None:
        for event in tui.events()[1]:
            if event.get("role") == "assistant" and isinstance(event.get("content"), list):
                parts = [c.get("text", "") for c in event["content"] if isinstance(c, dict) and c.get("type") == "text"]
                if parts:
                    text = "\n".join(parts)
        return text
    for event in _read_events(log):
        if host == "claude" and event.get("type") == "result" and isinstance(event.get("result"), str):
            text = event["result"]
        if host == "codex" and event.get("method") == "item/completed":
            item = (event.get("params") or {}).get("item") or {}
            if item.get("type") == "agentMessage" and isinstance(item.get("text"), str):
                text = item["text"]
    return text


def _tmux(*args: str) -> str:
    result = subprocess.run(["tmux", "-L", "uncamp-e2e", *args], capture_output=True, text=True)
    return result.stdout


def session_events(directory: Path) -> list[dict]:
    """Message events from a Grok Build session store, oldest first.

    The store is a SQLite key-value table of content-addressed blobs; message blobs are JSON
    (`{"role", "content"}`), the rest is binary. System and request-context blobs are dropped, so
    only the user's prompts, reasoning, replies, tool calls and tool results are kept.
    """
    import sqlite3
    path = directory / "session.sqlite"
    if not path.exists():
        return []
    events = []
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows = db.execute("select value from cursorDiskKV order by rowid").fetchall()
        db.close()
    except sqlite3.Error:
        return []
    for (blob,) in rows:
        try:
            event = json.loads(bytes(blob))
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict) or event.get("role") not in ("user", "assistant", "tool"):
            continue
        if "requestContextCompleteness" in json.dumps(event.get("providerOptions") or {}):
            continue
        event.pop("providerOptions", None)
        events.append(event)
    return _name_mcp_calls(events)


def grok_stream_events(events: list[dict]) -> list[dict]:
    """Normalize headless Grok streaming-json calls/results without reading private stores."""
    normalized = []
    names = {}
    seen = set()
    for event in events:
        ident = event.get("toolCallId")
        if event.get("type") == "tool_call" and ident not in seen:
            seen.add(ident)
            name, args = event.get("toolName", ""), event.get("rawInput") or {}
            if name == "use_tool":
                name, args = args.get("tool_name", name), args.get("tool_input") or {}
            names[ident] = name
            normalized.append({"role":"assistant", "content":[{"type":"tool-call", "toolName":name,
                               "toolCallId":ident, "args":args}]})
        elif event.get("type") == "tool_call_update" and event.get("status") in ("completed", "failed"):
            normalized.append({"role":"tool", "content":[{"type":"tool-result", "toolName":names.get(ident, ""),
                               "toolCallId":ident, "result":event.get("content")}]})
    return normalized


def _name_mcp_calls(events: list[dict]) -> list[dict]:
    """Grok Build calls MCP tools through `CallDynamicTool {namespace, toolName, arguments}` and looks their
    schemas up with `GetDynamicTools`. Name a call after its MCP tool (`project_resources__record_resource_identity`, result
    included) so the counters see it, and keep schema lookups from counting as calls."""
    named: dict[str, str] = {}
    for event in events:
        for part in event["content"] if isinstance(event.get("content"), list) else []:
            if not isinstance(part, dict) or part.get("type") not in ("tool-call", "tool-result"):
                continue
            args = part.get("args") if isinstance(part.get("args"), dict) else {}
            if part.get("toolName") == "GetDynamicTools" and "toolName" in args:
                args["describes"] = args.pop("toolName")
            elif part.get("toolName") == "CallDynamicTool" and part.get("type") == "tool-call":
                named[part.get("toolCallId")] = f"{args.get('namespace', '')}__{args.get('toolName', '')}"
            if part.get("toolName") == "CallDynamicTool" and part.get("toolCallId") in named:
                part["toolName"] = named[part["toolCallId"]]
    return events


class CursorTui:
    """The interactive cursor-agent in a detached tmux pane, driven by send-keys.

    `cursor-agent -p` keeps a turn open while any background command it started is still running (it waits
    for the task notification), so servers cannot be left running across turns there. The interactive
    client ends the turn and keeps the background task, like the Cursor app. A turn is busy while the footer
    offers "Ctrl+c:cancel". Tool calls are read afterwards from the agent's own session store
    (`~/.grok/agent-host/sessions/<id>/session.sqlite`, Grok Build 2.x).
    """

    def __init__(self, project: Path, model: str, tracked: list[int]):
        import secrets
        self.name = f"cursor-{secrets.token_hex(3)}"
        self.project = project
        self.started = time.time()
        import shlex
        env = _env()
        prefix = f"env PATH={shlex.quote(env['PATH'])} VIRTUAL_ENV={shlex.quote(env['VIRTUAL_ENV'])} " if "VIRTUAL_ENV" in env else ""
        command = f"{prefix}{CURSOR_BIN} --model {model} --force --trust --approve-mcps --workspace {project}"
        _tmux("new-session", "-d", "-s", self.name, "-x", "200", "-y", "60", "-c", str(project), command)
        pid = _tmux("display-message", "-p", "-t", self.name, "#{pane_pid}").strip()
        if pid.isdigit():
            tracked.append(int(pid))

    def pane(self) -> str:
        return _tmux("capture-pane", "-p", "-t", self.name)

    def alive(self) -> bool:
        return subprocess.run(["tmux", "-L", "uncamp-e2e", "has-session", "-t", self.name],
                              capture_output=True).returncode == 0

    @staticmethod
    def is_ready(screen: str) -> bool:
        """Grok Build 2.x shows an input box whose line starts with `❯` once it can take a prompt."""
        return bool(re.search(r"^\s*│ ❯", screen, re.M)) and "╰" in screen

    @staticmethod
    def is_busy(screen: str) -> bool:
        return "Ctrl+c:cancel" in screen or "ctrl+c to stop" in screen

    def wait_ready(self, timeout: float = 90) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.is_ready(self.pane()):
                return True
            time.sleep(1)
        return False

    def turn(self, prompt: str) -> str:
        _tmux("send-keys", "-t", self.name, "-l", " ".join(prompt.split()))
        time.sleep(1)
        _tmux("send-keys", "-t", self.name, "Enter")
        started = last_change = time.time()
        busy_seen = False
        idle_polls = 0
        last = ""
        while True:
            time.sleep(2)
            if not self.alive():
                return "cursor-agent exited"
            screen = self.pane()
            now = time.time()
            if screen != last:
                last, last_change = screen, now
            busy = self.is_busy(screen)
            busy_seen = busy_seen or busy
            if not busy and (busy_seen or now - started > 20) and self.is_ready(screen):
                idle_polls += 1
                if idle_polls >= 3:
                    return ""
            else:
                idle_polls = 0
            if now - last_change > IDLE_TIMEOUT:
                return f"stalled: screen unchanged for {IDLE_TIMEOUT}s"
            if now - started > TURN_TIMEOUT:
                return f"turn timeout after {TURN_TIMEOUT}s"

    def session_dir(self) -> Path | None:
        """This run's session in the agent-host store: the newest whose workspace is the project."""
        wanted = {str(self.project), str(self.project.resolve())}
        best, best_at = None, 0
        for meta in Path.home().glob(".grok/agent-host/sessions/*/meta.json"):
            try:
                data = json.loads(meta.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            at = data.get("updatedAtMs", 0)
            if wanted & set(data.get("workspacePaths") or []) and at >= (self.started - 5) * 1000 and at > best_at:
                best, best_at = meta.parent, at
        return best

    def events(self) -> tuple[str | None, list[dict]]:
        """Session id and message events (prompt, reasoning, text, tool calls and results), in order."""
        directory = self.session_dir()
        return (directory.name if directory else None), session_events(directory) if directory else []

    def close(self) -> str:
        # Grok Build 2.x ignores Ctrl+C at the prompt; `/exit` quits it cleanly, like leaving the Cursor app.
        _tmux("send-keys", "-t", self.name, "-l", "/exit")
        time.sleep(1)
        _tmux("send-keys", "-t", self.name, "Enter")
        for _ in range(15):
            if not self.alive():
                return ""
            time.sleep(1)
        _tmux("send-keys", "-t", self.name, "C-c")
        time.sleep(1)
        _tmux("send-keys", "-t", self.name, "C-c")
        for _ in range(10):
            if not self.alive():
                return ""
            time.sleep(1)
        _tmux("kill-session", "-t", self.name)
        return "cursor-agent did not quit on /exit or ctrl+c; tmux session killed"


def run_cursor_tui(project: Path, turns: list[str], log: Path, model: str, tracked: list[int], before_exit=None,
                   confirm: str | None = None) -> dict:
    errors = []
    tui = CursorTui(project, model, tracked)
    if not tui.wait_ready():
        errors.append("cursor-agent never became ready")
    else:
        turns = list(turns)
        index = 0
        while index < len(turns):
            note = tui.turn(turns[index])
            index += 1
            if note:
                errors.append(note)
                break
            if index == len(turns) and confirm and asks_user(_last_reply("cursor", log, tui)):
                turns.append(confirm)  # the simulated user answers the agent's question, once
                confirm = None
    if before_exit:
        before_exit()
    note = tui.close()
    if note:
        errors.append(note)
    session, events = tui.events()
    if events:
        with log.open("a") as out:
            for event in events:
                out.write(json.dumps(event) + "\n")
    else:
        errors.append("no Cursor session found")
    return {"session": session, "errors": errors, "driver": "cursor-agent TUI in tmux"}


class AppServer:
    """Minimal JSON-RPC client for `codex app-server` over stdio. Every server line is logged raw."""

    def __init__(self, project: Path, log: Path, tracked: list[int]):
        command = ["codex", "app-server", "-c", 'model_reasoning_effort="low"', "--disable", "hooks"]
        self.proc = subprocess.Popen(command, cwd=project, env=_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        tracked.append(self.proc.pid)
        self.log = log
        self.next_id = 0
        self.responses: dict = {}
        self.completed_turns: list[dict] = []
        self.last_activity = time.time()
        self.cond = threading.Condition()
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _send(self, message: dict) -> None:
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def _reader(self) -> None:
        with self.log.open("a") as out:
            for line in self.proc.stdout:
                out.write(line)
                out.flush()
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                with self.cond:
                    self.last_activity = time.time()
                    if "id" in message and "method" in message:  # a request from the server
                        self._answer(message)
                    elif "id" in message:
                        self.responses[message["id"]] = message
                    elif message.get("method") == "turn/completed":
                        self.completed_turns.append(message.get("params") or {})
                    self.cond.notify_all()
        with self.cond:
            self.responses["closed"] = True
            self.cond.notify_all()

    def _answer(self, request: dict) -> None:
        # approvalPolicy is "never", so these should not come; answer them like a permissive user would.
        method = request.get("method", "")
        if method.endswith("requestApproval"):
            result = {"decision": "accept"}
        elif method == "mcpServer/elicitation/request":
            result = {"action": "accept", "content": {}}
        else:
            self._send({"id": request["id"], "error": {"code": -32601, "message": f"unsupported in e2e: {method}"}})
            return
        self._send({"id": request["id"], "result": result})

    def request(self, method: str, params: dict, timeout: float = 120) -> dict:
        with self.cond:
            self.next_id += 1
            ident = self.next_id
        self._send({"id": ident, "method": method, "params": params})
        with self.cond:
            if not self.cond.wait_for(lambda: ident in self.responses or "closed" in self.responses, timeout=timeout):
                raise RuntimeError(f"{method}: no response in {timeout}s")
            response = self.responses.get(ident)
        if not response or "error" in response:
            raise RuntimeError(f"{method}: {(response or {}).get('error', 'server closed')}")
        return response.get("result") or {}

    def wait_turn(self, count: int) -> str:
        started = time.time()
        with self.cond:
            while len(self.completed_turns) < count:
                if "closed" in self.responses:
                    return "app-server exited"
                now = time.time()
                if now - self.last_activity > IDLE_TIMEOUT:
                    return f"stalled: no output for {IDLE_TIMEOUT}s"
                if now - started > TURN_TIMEOUT:
                    return f"turn timeout after {TURN_TIMEOUT}s"
                self.cond.wait(timeout=5)
        status = (self.completed_turns[count - 1].get("turn") or {}).get("status")
        return "" if status in (None, "completed") else f"turn status {status}"

    def close(self) -> str:
        try:
            self.proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            self.proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            return "app-server did not exit after stdin closed; terminated"
        self.thread.join(timeout=10)
        return ""


def run_codex(project: Path, turns: list[str], log: Path, model: str, tracked: list[int], before_exit=None,
              confirm: str | None = None) -> dict:
    errors = []
    server = AppServer(project, log, tracked)
    thread_id = None
    try:
        server.request("initialize", {"clientInfo": {"name": "uncamp-e2e", "title": "uncamp e2e", "version": "1"}})
        server._send({"method": "initialized"})
        thread = server.request("thread/start", {"cwd": str(project), "model": model, "approvalPolicy": "never",
                                                 "sandbox": "danger-full-access"})
        thread_id = (thread.get("thread") or {}).get("id")
        turns = list(turns)
        index = 0
        while index < len(turns):
            server.request("turn/start", {"threadId": thread_id, "input": [{"type": "text", "text": turns[index]}],
                                          "effort": "low"})
            index += 1
            note = server.wait_turn(index)
            if note:
                errors.append(note)
                break
            if index == len(turns) and confirm and asks_user(_last_reply("codex", log)):
                turns.append(confirm)
                confirm = None
        if before_exit:
            before_exit()
    except (RuntimeError, BrokenPipeError, OSError) as exc:
        errors.append(str(exc)[:200])
    note = server.close()
    if note:
        errors.append(note)
    return {"session": thread_id, "errors": errors}


def run_claude(project: Path, turns: list[str], log: Path, model: str, tracked: list[int], before_exit=None,
               confirm: str | None = None) -> dict:
    command = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--model", model, "--settings", json.dumps({"disableAllHooks": True}), "--dangerously-skip-permissions"]
    errors = []
    results = 0
    lock = threading.Condition()
    proc = subprocess.Popen(command, cwd=project, env=_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    tracked.append(proc.pid)

    def reader():
        nonlocal results
        with log.open("a") as out:
            for line in proc.stdout:
                out.write(line)
                out.flush()
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "result":
                    with lock:
                        results += 1
                        lock.notify_all()
        with lock:
            results = 10**6  # process ended
            lock.notify_all()

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    turns = list(turns)
    index = 0
    while index < len(turns):
        prompt = turns[index]
        index += 1
        message = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": prompt}]}}
        try:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        except BrokenPipeError:
            errors.append("claude exited early")
            break
        with lock:
            if not lock.wait_for(lambda: results >= index, timeout=TURN_TIMEOUT):
                errors.append(f"turn timeout after {TURN_TIMEOUT}s")
                break
        if index == len(turns) and confirm and asks_user(_last_reply("claude", log)):
            turns.append(confirm)
            confirm = None
    if before_exit:
        before_exit()
    try:
        proc.stdin.close()
    except BrokenPipeError:
        pass
    try:
        proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
        errors.append("claude did not exit after the last turn")
        proc.kill()
        proc.wait()
    thread.join(timeout=10)
    return {"session": _session_id(_read_events(log)), "errors": errors}


def run_session(host: str, project: Path, turns: list[str], log: Path, tracked: list[int], model: str | None = None,
                before_exit=None, confirm: str | None = None) -> dict:
    """Run the session. confirm is what the simulated user says if the agent ends the last turn with a
    question (asked at most once). before_exit, if given, is called after the last turn while the agent is still open
    (Claude and Codex); for Cursor every turn's CLI has already exited, so it is called at the end."""
    model = model or MODELS[host]
    started = time.time()
    if host == "claude":
        result = run_claude(project, turns, log, model, tracked, before_exit, confirm)
    elif host == "codex":
        result = run_codex(project, turns, log, model, tracked, before_exit, confirm)
    elif os.environ.get("UNCAMP_E2E_CURSOR_PRINT"):  # the old per-turn -p driver, for comparison
        result = run_cursor(project, turns, log, model, tracked)
        if before_exit:
            before_exit()
    else:
        result = run_cursor_tui(project, turns, log, model, tracked, before_exit, confirm)
    result["seconds"] = round(time.time() - started)
    result["model"] = model
    return result


def events(log: Path) -> list[dict]:
    return _read_events(log)
