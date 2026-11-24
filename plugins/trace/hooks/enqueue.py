#!/usr/bin/env python3
"""End-hook adapter. Queue host metadata and detach session completion."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from resolve_shared import load_trace_runtime


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default="stop")
    parser.add_argument("--host", default="")
    parser.add_argument("--drain", action="store_true")
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    here = Path(__file__).resolve()
    if load_trace_runtime(here) is None:
        return 0
    from trace_runtime.hook_lifecycle import diagnose, enqueue, finish, project_for, read_payload
    from trace_runtime.hook_queue import drain_hooks

    if args.worker:
        finish(json.loads(args.worker))
        return 0
    try:
        if args.drain:
            print(json.dumps(drain_hooks(project_for({})[0])))
        else:
            enqueue(read_payload(), args.host, args.event, here)
    except Exception as exc:
        diagnose(exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
