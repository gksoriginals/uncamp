#!/usr/bin/env python3
"""Record a session baseline. Prints a short JSON summary.

``--caches`` is a JSON file, or ``-`` for stdin:
``{"cache_paths": ["/absolute/path"]}`` or a JSON list of absolute paths.
Those paths are measured with the platform cache roots. They are not a
built-in tool list.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.storage import cache_paths_from_json  # noqa: E402
from trace_runtime.session_lifecycle import ensure_window, resolve  # noqa: E402
from trace_runtime.core import SchemaError  # noqa: E402


def _load_json(spec: str | None) -> object | None:
    if not spec:
        return None
    if spec == "-":
        raw = sys.stdin.read()
    else:
        path = Path(spec)
        if not path.is_file():
            raise SchemaError("cache JSON must be a file path or - for stdin")
        raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    return json.loads(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id")
    parser.add_argument("--project-id")
    parser.add_argument("--agent", default="unknown")
    parser.add_argument("--caches", help="JSON file of cache_paths, or - for stdin")
    args = parser.parse_args(argv)
    try:
        payload = _load_json(args.caches)
        cache_paths = [str(path) for path in cache_paths_from_json(payload)] if payload is not None else None
        root, identifier, _, anchor, rows = resolve(args.project_root, args.session_id)
        document = ensure_window(root, identifier, anchor, rows, project_id=args.project_id,
                                 agent=args.agent, cache_paths=cache_paths)
    except (SchemaError, OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"session-start failed: {exc}", file=sys.stderr)
        return 1
    metrics = document["baseline"]["metrics"]
    print(json.dumps({
        "ok": True,
        "session_id": document["session_id"],
        "started_at": document["started_at"],
        "late_open": document.get("late_open", False),
        "processes": metrics["processes"],
        "disk_bytes": metrics["disk_bytes"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
