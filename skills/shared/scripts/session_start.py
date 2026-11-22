#!/usr/bin/env python3
"""Record a session baseline. Prints a short JSON summary."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shared_path import ensure_shared  # noqa: E402

ensure_shared()

from shared.health import open_session  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--agent", default="unknown")
    args = parser.parse_args(argv)
    document = open_session(
        args.project_root,
        session_id=args.session_id,
        project_id=args.project_id,
        agent=args.agent,
    )
    metrics = document["baseline"]["metrics"]
    print(json.dumps({
        "ok": True,
        "session_id": document["session_id"],
        "started_at": document["started_at"],
        "processes": metrics["processes"],
        "disk_bytes": metrics["disk_bytes"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
