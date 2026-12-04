"""Drive a real multi-turn session through each agent's own CLI.

Claude keeps one process alive for the whole session (stream-json input), like an open terminal.
Codex and Cursor run one CLI process per turn and resume the same session id, which is how their
non-interactive CLIs continue a conversation. Raw events go to a log file and are never printed.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

MODELS = {"codex": "gpt-6-luna", "claude": "sonnet", "cursor": "composer-2.5"}
TURN_TIMEOUT = 600


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("TRACE_")}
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
    if host == "codex":
        common = ["--json", "-m", model, "-c", 'model_reasoning_effort="low"', "-c", 'approval_policy="never"',
                  "-c", 'sandbox_mode="danger-full-access"', "--disable", "hooks", "--skip-git-repo-check"]
        if session:
            return ["codex", "exec", "resume", session, *common, prompt]
        return ["codex", "exec", *common, "-C", str(project), prompt]
    if host == "cursor":
        command = ["cursor-agent", "-p", "--output-format", "stream-json", "--model", model,
                   "--force", "--trust", "--approve-mcps", "--workspace", str(project)]
        if session:
            command += ["--resume", session]
        return command + [prompt]
    raise ValueError(host)


def run_resumed(host: str, project: Path, turns: list[str], log: Path, model: str, tracked: list[int]) -> dict:
    session = None
    errors = []
    with log.open("a") as out:
        for prompt in turns:
            start = len(_read_events(log))
            proc = subprocess.Popen(_command(host, prompt, session, project, model), cwd=project, env=_env(),
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
            tracked.append(proc.pid)
            try:
                proc.wait(timeout=TURN_TIMEOUT)
            except subprocess.TimeoutExpired:
                errors.append(f"turn timeout after {TURN_TIMEOUT}s")
                proc.kill()
                proc.wait()
            if proc.returncode:
                errors.append(f"exit {proc.returncode}")
            out.flush()
            session = session or _session_id(_read_events(log)[start:])
            if not session:
                errors.append("no session id")
                break
    return {"session": session, "errors": errors}


def run_claude(project: Path, turns: list[str], log: Path, model: str, tracked: list[int]) -> dict:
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
    for index, prompt in enumerate(turns, 1):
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


def run_session(host: str, project: Path, turns: list[str], log: Path, tracked: list[int], model: str | None = None) -> dict:
    model = model or MODELS[host]
    started = time.time()
    if host == "claude":
        result = run_claude(project, turns, log, model, tracked)
    else:
        result = run_resumed(host, project, turns, log, model, tracked)
    result["seconds"] = round(time.time() - started)
    result["model"] = model
    return result


def events(log: Path) -> list[dict]:
    return _read_events(log)
