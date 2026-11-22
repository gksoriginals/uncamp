"""Read numeric usage only from explicit host usage fields or a host transcript."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

FIELDS = {
    "input": ("input", "input_tokens", "prompt_tokens"),
    "output": ("output", "output_tokens", "completion_tokens"),
    "total": ("total", "total_tokens"),
    "trace": ("trace", "trace_tokens"),
    "session": ("session", "session_tokens"),
}


def counts(data: dict | None) -> dict:
    result = {}
    source = {key.replace("_", "").lower(): value for key, value in (data or {}).items()}
    for target, keys in FIELDS.items():
        for key in keys:
            value = source.get(key.replace("_", ""))
            if type(value) is int and value >= 0:
                result[target] = value
                break
    if "input" in result and "output" in result:
        result.setdefault("total", result["input"] + result["output"])
    return result


def token_report(data: dict | None, *, reason: str = "Host and CLI supplied no token usage") -> dict:
    usage = counts(data)
    if not usage:
        return {"status": "unknown", "reason": (data or {}).get("reason") or reason}
    return {"status": "known", **usage}


def usage_fields(row: dict) -> tuple[dict, dict]:
    """Return cumulative and per-response usage without inspecting message text."""
    nodes = [row]
    while nodes:
        node = nodes.pop(0)
        keys = {key.replace("_", "").lower(): value for key, value in node.items()}
        total = keys.get("totaltokenusage") or keys.get("totalusage") or keys.get("cumulativeusage")
        if isinstance(total, dict) and counts(total):
            return counts(total), {}
        direct = counts(node)
        if direct:
            return {}, direct
        for key in ("message", "payload", "response", "info", "usage", "tokenusage", "lasttokenusage", "tokens", "data"):
            value = keys.get(key)
            if isinstance(value, dict):
                nodes.append(value)
    return {}, {}


def host_usage(payload: dict, project: Path) -> dict:
    cumulative, direct = usage_fields(payload)
    if cumulative or direct:
        return cumulative or direct
    path = payload.get("transcript_path") or payload.get("transcriptPath")
    if not isinstance(path, str) or not path:
        return token_report(None, reason="Host hook supplied neither usage nor a transcript")
    transcript = Path(path).expanduser()
    if not transcript.is_absolute():
        transcript = project / transcript
    try:
        # Resolve and validate before opening. Never follow a credential-file alias.
        transcript = transcript.resolve(strict=True)
        if transcript.suffix.lower() not in {".jsonl", ".json", ".ndjson"} or any(
            part.lower() in {"auth.json", "credentials.json", "keychain", "keychains", ".aws", ".ssh"} or part.lower().startswith(".env") or ".keychain" in part.lower()
            for part in transcript.parts
        ) or not stat.S_ISREG(transcript.stat().st_mode):
            raise ValueError("unsupported transcript path")
        fd = os.open(transcript, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, encoding="utf-8") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError("unsupported transcript type")
            if transcript.suffix.lower() == ".json":
                parsed = json.load(handle)
                rows = parsed if isinstance(parsed, list) else [parsed]
                return _transcript_usage(rows)
            return _transcript_usage(_json_lines(handle))
    except (OSError, ValueError, UnicodeError):
        return token_report(None, reason="Host transcript was unavailable or unsupported")


def _json_lines(handle):
    for line in handle:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def _transcript_usage(rows) -> dict:
    cumulative = {}
    responses = {}
    complete_turns = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        total, delta = usage_fields(row)
        if total or row.get("type") == "session.completed" and delta:
            cumulative = total or delta
        elif row.get("type") == "turn.completed" and delta:
            complete_turns[str(row.get("turn_id") or row.get("id") or index)] = delta
        elif delta:
            message = row.get("message") if isinstance(row.get("message"), dict) else {}
            responses[str(message.get("id") or row.get("message_id") or row.get("id") or index)] = delta
    if cumulative:
        return cumulative
    combined = {}
    for delta in (complete_turns or responses).values():
        for key, value in delta.items():
            combined[key] = combined.get(key, 0) + value
    return token_report(combined, reason="Host transcript contained no numeric token usage")
