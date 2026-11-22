#!/usr/bin/env python3
"""Close a session: stop owned workloads, score the baseline, print a short report.

Tokens, when supplied, come from a JSON file or stdin: {"trace": N, "session": N}.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.health import close_session  # noqa: E402
from shared.schemas import SchemaError  # noqa: E402


def _tokens(spec: str | None) -> dict | None:
    if not spec:
        return None
    if spec == "-":
        raw = sys.stdin.read()
    else:
        path = Path(spec)
        if not path.is_file():
            raise SchemaError("token JSON must be a file path or - for stdin")
        raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise SchemaError("token JSON must be an object")
    return {"trace": data.get("trace"), "session": data.get("session")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--tokens", help="JSON file, or - for stdin. Never inline shell text.")
    parser.add_argument("--setup-before", type=int, default=0)
    parser.add_argument("--setup-after", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        document = close_session(
            args.project_root,
            session_id=args.session_id,
            tokens=_tokens(args.tokens),
            setup_before=args.setup_before,
            setup_after=args.setup_after,
        )
    except (SchemaError, OSError, json.JSONDecodeError) as exc:
        print(f"session-end failed: {exc}", file=sys.stderr)
        return 1
    health = document.get("health") or {}
    print(json.dumps({
        "ok": True,
        "session_id": document["session_id"],
        "label": health.get("label"),
        "score": health.get("score"),
        "off_count": health.get("off_count"),
        "stopped": len(document.get("stopped") or []),
        "kept": len(document.get("kept") or []),
        "tokens": document.get("tokens"),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
