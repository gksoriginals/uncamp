#!/usr/bin/env python3
"""Close a session: stop owned workloads, score the baseline, print a short report.

Tokens, when supplied, come from a JSON file or stdin: {"input": N, "output": N, "total": N}.
``--caches`` is a JSON file or stdin: {"cache_paths": ["/absolute/path"]}.
When both arguments are ``-``, one stdin object may carry both keys.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.cli_session import LATE_WARNING, resolve
from shared.coverage_ledger import record_pass
from shared.hook_queue import consume_pending
from shared.session_contract import session_file
from shared.footprint import cache_paths_from_json  # noqa: E402
from shared.health import close_session  # noqa: E402
from shared.schemas import SchemaError  # noqa: E402


def _read_spec(spec: str | None, shared: dict) -> object | None:
    if not spec:
        return None
    if spec == "-":
        if "stdin" not in shared:
            shared["stdin"] = sys.stdin.read()
        raw = shared["stdin"]
    else:
        path = Path(spec)
        if not path.is_file():
            raise SchemaError("JSON must be a file path or - for stdin")
        raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    return json.loads(raw)


def _tokens(spec: str | None, shared: dict) -> dict | None:
    data = _read_spec(spec, shared)
    if data is None:
        return None
    if not isinstance(data, dict):
        raise SchemaError("token JSON must be an object")
    return data


def _cache_paths(spec: str | None, shared: dict) -> list[str] | None:
    data = _read_spec(spec, shared)
    if data is None:
        return None
    return [str(path) for path in cache_paths_from_json(data)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    parser.add_argument("--tokens", help="JSON file, or - for stdin. Never inline shell text.")
    parser.add_argument("--caches", help="JSON file of cache_paths, or - for stdin")
    parser.add_argument("--setup-before", type=int, default=0)
    parser.add_argument("--setup-after", type=int, default=0)
    args = parser.parse_args(argv)
    shared: dict = {}
    try:
        root, identifier, aliases, anchor, _ = resolve(args.project_root, args.session_id)
        if not session_file(root, identifier).is_file():
            print(LATE_WARNING, file=sys.stderr)
        document = close_session(
            root,
            session_id=identifier,
            aliases=aliases,
            host_anchor=anchor,
            tokens=_tokens(args.tokens, shared),
            cache_paths=_cache_paths(args.caches, shared),
            setup_before=args.setup_before,
            setup_after=args.setup_after,
        )
        handled = consume_pending(root, session_ids={identifier, *aliases})
        if handled:
            record_pass(root, session_ids=[identifier], drained=handled, source="session-end")
    except (SchemaError, OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"session-end failed: {exc}", file=sys.stderr)
        return 1
    health = document.get("health") or {}
    print(json.dumps({
        "ok": True,
        "session_id": document["session_id"],
        "label": health.get("label"),
        "score": health.get("score"),
        "reliability": health.get("reliability"),
        "reason": health.get("reason"),
        "late_open": document.get("late_open", False),
        "off_count": health.get("off_count"),
        "stopped": len(document.get("stopped") or []),
        "kept": len(document.get("kept") or []),
        "candidates": document.get("candidates") or [],
        "tokens": document.get("tokens"),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
