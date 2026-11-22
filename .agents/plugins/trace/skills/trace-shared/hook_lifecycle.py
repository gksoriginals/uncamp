"""Start and close Trace windows at host lifecycle boundaries."""

from __future__ import annotations

import json
import os
import select
import shlex
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .coverage_ledger import record_cue, record_pass
from .diagnostics import append_diagnostic
from .footprint import cache_paths_from_json
from .health import close_session, open_session
from .hook_queue import consume_pending, enqueue_hook, hook_event, is_end
from .project_root import trace_project_root
from .project_scope import skills_may_act
from .session_contract import parse_stamp, session_file
from .session_identity import bind_host, env_id, payload_ids, process_context
from .thresholds import HOOK_PROCESS_PROBE_TIMEOUT_SECONDS
from .usage import usage_fields, host_usage
from .wake import assess_project_wake, format_wake_hook_output
from .workloads import list_processes


def read_payload() -> dict:
    """Read one JSON object without waiting for hosts that leave stdin open."""
    if sys.stdin.isatty():
        return {}
    fd = sys.stdin.fileno()
    data = bytearray()
    while select.select([fd], [], [], 0.05)[0]:
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        data.extend(chunk)
        try:
            parsed = json.loads(data)
        except (ValueError, UnicodeError):
            continue
        return parsed if isinstance(parsed, dict) else {}
    return {}


def project_for(payload: dict) -> tuple[Path, Path]:
    cwd = os.environ.get("TRACE_PROJECT") or payload.get("cwd") or Path.cwd()
    work = Path(cwd).expanduser().resolve()
    root = trace_project_root(work)
    roots = payload.get("workspace_roots")
    if not payload.get("cwd") and not os.environ.get("TRACE_PROJECT") and isinstance(roots, list) and len(roots) == 1:
        workspace = Path(roots[0]).expanduser().resolve()
        return trace_project_root(workspace), workspace
    return root, work


def effective_host(configured: str, payload: dict) -> str:
    if payload.get("cursor_version"):
        return "cursor"
    # Codex deliberately exports CLAUDE_PLUGIN_ROOT for compatibility. Old
    # marketplace copies can still pass --host claude under that runtime.
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("PLUGIN_ROOT"):
        return "codex"
    return configured or os.environ.get("TRACE_HOST") or "unknown"


def cli_path(root: Path) -> Path:
    local = root / ".trace" / "bin" / "tracectl"
    return local if local.is_file() else Path(__file__).parent / "scripts" / "tracectl"


def start(payload: dict, configured_host: str) -> dict:
    captured_at = datetime.now(timezone.utc).isoformat()
    root, work = project_for(payload)
    if not skills_may_act(root):
        return {}
    host = effective_host(configured_host, payload)
    rows = list_processes()
    anchor, fallback = process_context(rows)
    ids = payload_ids(payload)
    explicit = (ids[0] if ids else "") or env_id()
    identifier = explicit or fallback
    if explicit:
        bind_host(root, fallback, explicit)
    cache_paths = [str(path) for path in cache_paths_from_json({"cache_paths": payload.get("cache_paths", [])})]
    document = open_session(root, session_id=identifier, project_id=root.name, agent=host,
                            process_rows=rows, captured_at=captured_at, late_open=not bool(explicit),
                            host_anchor=anchor, require_host_link=True, cache_paths=cache_paths, reopen=True)
    assessment = assess_project_wake(root)
    consumed = consume_pending(root, include_unscoped=True)
    if consumed:
        record_pass(root, drained=consumed, host=host, source="session-start")
    executable = shlex.quote(str(cli_path(root)))
    scoped = f"{executable} brief --session-id {shlex.quote(identifier)} --project-root {shlex.quote(str(work))}"
    warning = " Warning: this session opened late and its health baseline is partial." if document.get("late_open") else ""
    assessment["message"] = (
        f"Trace session ID: {identifier}. Use this exact ID. Run `{scoped}`. "
        f"Use `{executable}` for all Trace commands. "
        f"For bare tracectl, first run `export PATH={shlex.quote(str(cli_path(root).parent))}:\"$PATH\"`."
        f"{warning}\n{assessment.get('message') or ''}"
    ).strip()
    assessment["wake"] = True
    rendered = format_wake_hook_output(assessment, host=host)
    session_env = {"TRACE_SESSION_ID": identifier,
                   "PATH": str(cli_path(root).parent) + os.pathsep + os.environ.get("PATH", "")}
    if host == "cursor":
        rendered["env"] = session_env
    elif host == "claude" and os.environ.get("CLAUDE_ENV_FILE"):
        try:
            path = Path(os.environ["CLAUDE_ENV_FILE"])
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "a", encoding="utf-8") as handle:
                if stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                    handle.writelines(f"export {key}={shlex.quote(value)}\n" for key, value in session_env.items())
        except OSError:
            pass
    return rendered


def enqueue(payload: dict, configured_host: str, event: str, adapter: Path) -> None:
    root, work = project_for(payload)
    if not (root / ".trace").is_dir() or (root / ".trace" / "opt-out").is_file():
        return
    name = hook_event(payload, event)
    host = effective_host(configured_host, payload)
    ids = payload_ids(payload)
    identifier = (ids[0] if ids else "") or env_id()
    anchor, fallback = (None, "")
    if not identifier:
        anchor, fallback = process_context(list_processes(timeout=HOOK_PROCESS_PROBE_TIMEOUT_SECONDS))
        if session_file(root, fallback).is_file():
            identifier = fallback
    if identifier and identifier not in ids:
        ids.append(identifier)
    stamp = datetime.now(timezone.utc).isoformat()
    meta = {"hook_event_name": name}
    if identifier:
        meta["session_id"] = identifier
    if isinstance(payload.get("cwd"), str):
        meta["cwd"] = str(work)
    record = {"schema_version": 1, "kind": "hook", "event": name, "host": host,
              "project": str(root), "enqueued_at": stamp, "meta": meta}
    managed = skills_may_act(root) and is_end(record) and bool(identifier)
    if managed:
        record["lifecycle"] = True
    if not managed:
        _record_hook(root, record)
        return
    if not fallback:
        anchor, fallback = process_context(list_processes(timeout=HOOK_PROCESS_PROBE_TIMEOUT_SECONDS))
    cumulative, delta = usage_fields(payload)
    data = {"usage": cumulative or delta}
    transcript = payload.get("transcript_path") or payload.get("transcriptPath")
    if isinstance(transcript, str):
        data["transcript_path"] = transcript
    duration = payload.get("duration_ms", payload.get("durationMs"))
    cutoff = None
    if type(duration) is int and duration > 0:
        try:
            cutoff = (parse_stamp(stamp) - timedelta(milliseconds=duration)).isoformat()
        except OverflowError:
            pass
    packet = {"project": str(root), "work": str(work), "ids": [*ids, fallback],
              "stamp": stamp, "host": host, "data": data, "anchor": anchor, "cue": record,
              "provenance_started_at": cutoff}
    if os.environ.get("TRACE_HOOK_SYNC") == "1":
        finish(packet)
        return
    log = root / ".trace" / "hook-worker.log"
    fd = os.open(log, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        subprocess.Popen([sys.executable, str(adapter), "--worker", json.dumps(packet)],
                         stdin=subprocess.DEVNULL, stdout=handle, stderr=handle, start_new_session=True)


def _record_hook(root: Path, record: dict) -> bool:
    home = Path(os.environ.get("TRACE_HOME", str(Path.home() / ".trace")))
    if not enqueue_hook(root, home, record):
        return False
    try:
        record_cue(root, session_id=record["meta"].get("session_id", ""), host=record["host"],
                   event=record["event"], enqueued_at=record["enqueued_at"], meta=record["meta"])
    except OSError:
        pass
    return True


def finish(packet: dict) -> dict:
    root = Path(packet["project"])
    if not skills_may_act(root):
        return {}
    if not _record_hook(root, packet["cue"]):
        return {}
    identifier, *aliases = packet["ids"]
    tokens = host_usage(packet["data"], Path(packet["work"]))
    result = close_session(root, session_id=identifier, aliases=aliases, tokens=tokens,
                           agent=packet["host"], host_anchor=packet["anchor"], ended_at=packet["stamp"],
                           provenance_started_at=packet["provenance_started_at"])
    handled = consume_pending(root, session_ids={identifier, *aliases}, before=parse_stamp(packet["stamp"]))
    if handled:
        record_pass(root, session_ids=[identifier], drained=handled, host=packet["host"], source="session-end")
    return result


def diagnose(exc: Exception) -> None:
    # Hook diagnostics contain the failure type only, never host payload or transcript text.
    try:
        root, _ = project_for({})
        if (root / ".trace").is_dir():
            append_diagnostic(root, f"lifecycle hook failed: {type(exc).__name__}")
    except OSError:
        pass
