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
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.hook_lifecycle import (
    hook_owned_and_live,
    LATE_WARNING, _safe_input_path, close_session, footprint_summary, resolve, session_summary,
)  # noqa: E402
from trace_runtime.coverage_ledger import record_pass
from trace_runtime.hook_queue import consume_pending
from trace_runtime.session import host_tokens, session_file
from trace_runtime.storage import cache_paths_from_json  # noqa: E402
from trace_runtime.core import SchemaError  # noqa: E402


def _read_spec(spec: str | None, shared: dict) -> object | None:
    if not spec:
        return None
    if spec == "-":
        if "stdin" not in shared:
            shared["stdin"] = sys.stdin.read()
        raw = shared["stdin"]
    else:
        path = _safe_input_path(spec, Path.cwd(), {".json", ".txt", Path(spec).suffix.lower()})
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
    return host_tokens(dict(data, source="cli"))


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
    parser.add_argument("--json", action="store_true", help="Print the full session receipt")
    args = parser.parse_args(argv)
    shared: dict = {}
    try:
        root, identifier, aliases, anchor, rows = resolve(args.project_root, args.session_id)
        if not session_file(root, identifier).is_file():
            print(LATE_WARNING, file=sys.stderr)
        elif hook_owned_and_live(root, identifier, rows):
            # ADR-0073: the host's SessionEnd hook closes this session; closing it early
            # would end the stop window before the session's workloads are done.
            print("This session is closed by the host's SessionEnd hook; nothing to do now.")
            return 0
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
    if args.json:
        print(json.dumps(document, ensure_ascii=False))
    else:
        print(session_summary(document))
        print(f'{len(document["stopped"])} stopped · {len(document["kept"])} kept · '
              f'{len(document.get("keep_failed") or [])} keep failed · '
              f'{len(document["candidates"])} candidates')
        print(footprint_summary(document))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
