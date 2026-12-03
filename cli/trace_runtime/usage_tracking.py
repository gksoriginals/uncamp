"""Host usage adapters and per-session token/output accounting."""

from __future__ import annotations

import json
import os
import re
import stat
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .core import atomic_write_text, exclusive_lock, HOOK_DEDUPE_BUCKET_SECONDS
from .record_queue import append_record
from .session import (
    counts,
    host_tokens,
    parse_stamp,
    read_session,
    session_file,
    token_report,
    trace_estimate,
    write_session,
)


# CLI output is metered outside helper dispatch so failures and verbose requests
# are included. The session lock orders append, checkpoints, and SessionEnd.

def _usage_file(root: Path, identifier: str, suffix: str) -> Path:
    return session_file(root, identifier).with_suffix(suffix)


def _unattributed_file(root: Path) -> Path:
    return root / ".trace" / "unattributed-usage.jsonl"


def measured_trace(root: Path, identifier: str) -> dict:
    calls_path = _usage_file(root, identifier, ".usage.jsonl")
    transcript_path = _usage_file(root, identifier, ".transcript.json")
    calls = []
    if calls_path.is_file():
        with calls_path.open(encoding="utf-8") as handle:
            calls = [row for row in _json_lines(handle) if isinstance(row, dict)]
    if not transcript_path.is_file():
        return trace_estimate(calls)
    transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
    matched = set()
    # The transcript can wrap several CLI invocations in a single tool call.
    # Trust whole tool output only when it contains Trace-only work; mixed shell
    # calls are marked by _sample and use exact CLI receipts as a lower bound.
    positions: dict[str, list[int]] = {}
    for index, call in enumerate(calls):
        positions.setdefault(call["command"], []).append(index)
    queues = {name: deque(indices) for name, indices in positions.items()}
    samples = []
    for entry in transcript:
        indices = [queues[name].popleft() for name in entry["commands"] if queues.get(name)]
        matched.update(indices)
        metered = sum(calls[index]["stdout_bytes"] + calls[index]["stderr_bytes"] for index in indices)
        transcript_bytes = 0 if entry.get("mixed_output_excluded") else entry["stdout_bytes"]
        samples.append({**entry, "stdout_bytes": max(transcript_bytes, metered)})
    # Position unobserved CLI receipts conservatively using the CLI call order.
    transcript_turns = max((entry["remaining_turns"] for entry in transcript), default=0)
    samples.extend(
        dict(call, remaining_turns=max(len(calls) - index, transcript_turns)
             if call["command"] == "session-start-hook" else len(calls) - index)
        for index, call in enumerate(calls) if index not in matched
    )
    return trace_estimate(samples, transcript=True)


def _update_usage(root: Path, document: dict, *, tokens: dict | None = None,
                  transcript_samples: list[dict] | None = None, agent: str = "unknown",
                  local_adapter: bool = False, stamp: str | None = None, final: bool = False) -> None:
    identifier = document["session_id"]
    stamp = stamp or datetime.now(timezone.utc).isoformat()
    previous = document.get("usage_checkpoint") or {}
    incoming = host_tokens(tokens)
    known = "status" not in incoming
    old = host_tokens(document.get("tokens"))
    old_stamp, new_stamp = parse_stamp(previous.get("at")), parse_stamp(stamp)
    newer = old_stamp is None or (new_stamp is not None and new_stamp >= old_stamp)
    authoritative = final and not previous.get("final")
    preferred = local_adapter and not previous.get("local_adapter")
    delta = abs((new_stamp - old_stamp).total_seconds()) if old_stamp and new_stamp else 0
    within_checkpoint = delta < HOOK_DEDUPE_BUCKET_SECONDS
    same_hook = final == bool(previous.get("final")) and within_checkpoint
    suppressed_duplicate = same_hook and previous.get("local_adapter") and not local_adapter
    ordered = (final or not previous.get("final")) and (newer or authoritative or preferred and same_hook)
    if tokens is not None and (known or "status" in old) and not suppressed_duplicate and (ordered or "status" in old):
        old = incoming
        document["usage_checkpoint"] = {"at": stamp, "final": final, "local_adapter": local_adapter}
    if agent != "unknown" and (local_adapter or not document.get("local_adapter")):
        document["agent"] = agent
        if local_adapter:
            document["local_adapter"] = True
    if transcript_samples is not None:
        path = _usage_file(root, identifier, ".transcript.json")
        prior = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        if len(transcript_samples) >= len(prior):
            atomic_write_text(path, json.dumps(transcript_samples, separators=(",", ":")) + "\n")
    document["tokens"] = token_report(old, trace=measured_trace(root, identifier))


def record_cli_usage(root: Path, identifier: str | None, command: str, stdout_bytes: int, stderr_bytes: int) -> None:
    if not identifier:
        path = _unattributed_file(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        append_record(path, {"command": command, "stdout_bytes": stdout_bytes, "stderr_bytes": stderr_bytes})
        return
    with exclusive_lock(session_file(root, identifier)):
        path = _usage_file(root, identifier, ".usage.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        append_record(path, {"command": command, "stdout_bytes": stdout_bytes, "stderr_bytes": stderr_bytes})
        if session_file(root, identifier).is_file():
            document = read_session(root, identifier)
            document["tokens"] = token_report(document.get("tokens"), trace=measured_trace(root, identifier))
            write_session(root, document)


def session_summary(document: dict, *, unattributed_count: int = 0) -> str:
    usage = token_report(document.get("tokens"))
    host = usage["host"]
    total = host.get("total")
    host_label = str(total) if total is not None else (
        ", ".join(f"{key} {host[key]}" for key in ("input", "output", "cached") if key in host) or "unknown"
    )
    health = document.get("health") or {}
    state = health.get("label") or ("Late baseline" if document.get("late_open") else "Open")
    trace = usage["trace"]
    return (f'Session {document["session_id"]} · {state} · Host tokens {host_label} · '
            f'Trace ~{trace["direct_estimate"]} direct / ~{trace["context_estimate"]} with context · '
            f'Unattributed CLI calls {unattributed_count}')


def unattributed_cli_count(root: Path) -> int:
    path = _unattributed_file(root)
    if not path.is_file():
        return 0
    with path.open(encoding="utf-8") as handle:
        return sum(1 for row in _json_lines(handle) if isinstance(row, dict))


def latest_session_id(root: Path) -> str | None:
    directory = Path(root) / ".trace" / "sessions"
    documents = []
    for path in directory.glob("*.json") if directory.is_dir() else ():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(document, dict) and document.get("session_id"):
            documents.append(document)
    if not documents:
        return None
    documents.sort(key=lambda row: str(row.get("ended_at") or row.get("started_at") or ""))
    return str(documents[-1]["session_id"])


def single_open_session_id(root: Path) -> str | None:
    directory = Path(root) / ".trace" / "sessions"
    opened = []
    for path in directory.glob("*.json") if directory.is_dir() else ():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(document, dict) and document.get("session_id") and not document.get("ended_at"):
            opened.append(str(document["session_id"]))
    return opened[0] if len(opened) == 1 else None


def footprint_summary(document: dict) -> str:
    outside = document.get("outside_project") or {}
    growth = outside.get("measured_growth_bytes", outside.get("bytes"))
    measured = f"{growth:,} B" if isinstance(growth, int) else "—"
    return (f'Measured outside growth {measured} · '
            f'{len(outside.get("unknown_start", []))} changed with unknown start · '
            f'{len(outside.get("unmeasured", []))} unmeasured')


# Host adapters translate documented transcript/stream shapes to numeric usage
# and Trace output sizes. Neither tool content nor host messages are persisted.

def usage_fields(row: dict) -> tuple[dict, dict]:
    nodes = [row]
    while nodes:
        node = nodes.pop(0)
        keys = {key.replace("_", "").lower(): value for key, value in node.items()}
        for key in ("totaltokenusage", "totalusage", "cumulativeusage"):
            total = keys.get(key)
            if isinstance(total, dict):
                parsed = counts(total)
                if parsed:
                    return parsed, {}
        direct = counts(node)
        if direct:
            return {}, direct
        for key in ("message", "payload", "response", "info", "usage", "tokenusage", "lasttokenusage", "tokens", "data"):
            value = keys.get(key)
            if isinstance(value, dict):
                nodes.append(value)
    return {}, {}


def _json_lines(handle):
    for line in handle:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def _safe_input_path(spec: str, project: Path, extensions: set[str]) -> Path:
    path = Path(spec).expanduser()
    if not path.is_absolute():
        path = project / path
    resolved = path.resolve(strict=True)
    if resolved.suffix.lower() not in extensions or any(
        part.lower() in {"auth.json", "credentials.json", "keychain", "keychains", ".aws", ".ssh"}
        or part.lower().startswith(".env") or ".keychain" in part.lower()
        for candidate in (path, resolved) for part in candidate.parts
    ) or not stat.S_ISREG(resolved.stat().st_mode):
        raise ValueError("Unsupported usage input path")
    return resolved


def _transcript_rows(spec: str, project: Path):
    path = _safe_input_path(spec, project, {".json", ".jsonl", ".ndjson"})
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("Unsupported usage input type")
        if path.suffix.lower() == ".json":
            value = json.load(handle)
            yield from value if isinstance(value, list) else [value]
        else:
            yield from _json_lines(handle)


def _default_transcript(host: str, identifier: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier):
        return None
    if host == "codex":
        sessions = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser() / "sessions"
        pattern = f"rollout-*-{identifier}.jsonl"
        matches = [*sessions.glob(pattern), *sessions.glob(f"*/*/*/{pattern}")]
    elif host == "claude":
        projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects"
        matches = list(projects.glob(f"*/{identifier}.jsonl"))
    elif host == "cursor":
        projects = Path.home() / ".cursor" / "projects"
        matches = [*projects.glob(f"*/agent-transcripts/{identifier}/{identifier}.jsonl"),
                   *projects.glob(f"*/agent-transcripts/{identifier}.jsonl")]
    else:
        return None
    return str(max(matches, key=lambda path: path.name)) if matches else None


_CLI_CALL = re.compile(r"(?:^|[\s/'\"])(tracectl)(?=[\s'\"]|$)['\"]?\s+([a-z][\w-]*)")
_TRACE_PATH = re.compile(
    r"(?:^|[\s/'\"])(?:\.trace(?:[/\s'\"$]|$)|trace_runtime/|"
    r"(?:\.cursor/skills/|\.claude/skills/|\.agents/skills/|skills/)"
    r"(?:trace(?:-hygienic-setup|-memory-writer|-session-end)?|hygienic-setup|session-end-cleanup|memory-writer)"
    r"(?:[/\s'\"$]|$))"
)


def _sample(args, output, turn: int, samples: list[dict]) -> None:
    command = args.get("command", "") if isinstance(args, dict) else args
    reference = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
    commands = []
    if isinstance(command, str):
        commands = [match[1].replace("_", "-") for match in _CLI_CALL.findall(command)]
    has_trace = bool(commands or _TRACE_PATH.search(reference))
    if not has_trace:
        return
    # A shell tool may batch project inspection and Trace reads together. Its
    # combined output cannot be attributed to Trace; keep only metered CLI
    # receipts for that call. Be conservative around shell composition.
    shell_command = command if isinstance(command, str) else ""
    segments = [part.strip() for part in re.split(r"&&|\|\||[;|]", shell_command) if part.strip()]
    mixed = len(segments) > 1 and any(
        not (_CLI_CALL.search(part) or _TRACE_PATH.search(part)) for part in segments
    )
    body = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    samples.append({"commands": commands, "stdout_bytes": len(body.encode("utf-8")),
                    "stderr_bytes": 0, "turn": turn,
                    "mixed_output_excluded": mixed})


def _inspect_transcript(rows, identifier: str, *, stream: bool = False) -> tuple[dict, list[dict]]:
    cumulative = {}
    responses = {}
    complete_turns = {}
    samples = []
    pending = {}
    model_calls = set()
    turn = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if row.get("session_id") and identifier and row["session_id"] != identifier:
            continue
        kind = row.get("type")
        total, delta = usage_fields(row)
        if kind == "result" and (total or delta):
            cumulative = total or delta
        elif not stream:
            if total or kind == "session.completed" and delta:
                cumulative = total or delta
            elif kind == "turn.completed" and delta:
                complete_turns[str(row.get("turn_id") or row.get("id") or index)] = delta
            elif delta:
                message = row.get("message") if isinstance(row.get("message"), dict) else {}
                responses[str(message.get("id") or row.get("id") or index)] = delta
        model = row.get("model_call_id")
        if isinstance(model, str) and model not in model_calls:
            model_calls.add(model)
            turn += 1
        if kind == "item.completed":
            item = row.get("item") or {}
            if item.get("type") == "command_execution":
                turn += 1
                _sample(item.get("command", ""), item.get("aggregated_output", ""), turn, samples)
        elif kind == "tool_call" and row.get("subtype") == "completed":
            for entry in (row.get("tool_call") or {}).values():
                if isinstance(entry, dict) and "args" in entry and "result" in entry:
                    _sample(entry["args"], entry["result"], turn, samples)
        elif kind == "response_item":
            item = row.get("payload") or {}
            call = item.get("call_id")
            if call and item.get("type") in {"function_call", "custom_tool_call"}:
                try:
                    args = json.loads(item.get("arguments") or item.get("input") or "{}")
                except (ValueError, TypeError):
                    args = item.get("input") or ""
                pending[call] = args
            elif call in pending and item.get("type") in {"function_call_output", "custom_tool_call_output"}:
                turn += 1
                _sample(pending.pop(call), item.get("output", ""), turn, samples)
        elif kind is None and row.get("role") == "assistant":
            # Cursor agent transcripts: one row per model turn; tool results are not stored,
            # so the metered CLI receipts supply sizes and this supplies positions.
            turn += 1
            content = (row.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    _sample(block.get("input") or {}, "", turn, samples)
        elif kind in {"assistant", "user"}:
            content = (row.get("message") or {}).get("content")
            if isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use" and block.get("id"):
                        pending[block["id"]] = block.get("input") or {}
                    elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                        turn += 1
                        _sample(pending.pop(block["tool_use_id"]), block.get("content", ""), turn, samples)
    for sample in samples:
        sample["remaining_turns"] = max(1, turn - sample.pop("turn") + 1)
    if cumulative:
        return cumulative, samples
    combined = {}
    for delta in (complete_turns or responses).values():
        for key, value in delta.items():
            combined[key] = (combined.get(key) or value) if isinstance(value, bool) else combined.get(key, 0) + value
    return combined, samples


def read_host_session(payload: dict, project: Path, host: str, identifier: str,
                      *, stream: str | None = None) -> tuple[dict, list[dict] | None]:
    cumulative, direct = usage_fields(payload)
    usage = cumulative or direct
    source = "hook payload"
    samples = None
    transcript = stream or payload.get("transcript_path") or payload.get("transcriptPath")
    if not isinstance(transcript, str) or not transcript:
        transcript = _default_transcript(host, identifier)
    reason = "Host supplied no usage or session transcript"
    if transcript:
        try:
            observed, samples = _inspect_transcript(_transcript_rows(transcript, project), identifier, stream=stream is not None)
            if not usage:
                usage = observed
                source = "stream result" if stream else "host transcript"
            reason = "Host transcript contained no numeric token usage"
        except (OSError, ValueError, UnicodeError):
            reason = "Host transcript was unavailable or unsupported"
    return ({**usage, "source": source} if usage else {"status": "unknown", "reason": reason}), samples
