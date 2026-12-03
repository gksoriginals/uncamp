#!/usr/bin/env python3
"""Attach host usage to an existing session without stopping workloads."""
import argparse
import sys
from pathlib import Path

from _runtime_path import ensure_trace_runtime

ensure_trace_runtime()

from session_end import _tokens
from trace_runtime.core import SchemaError
from trace_runtime.session_lifecycle import checkpoint_usage, read_host_session, session_summary
from trace_runtime.project_root import skills_may_act, trace_project_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session", "--session-id", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--from-stream", help="Cursor stream-json output file")
    source.add_argument("--tokens", help="Usage JSON file, or - for stdin")
    args = parser.parse_args()
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print("Project is not Trace-configured or is opted out.", file=sys.stderr)
        return 1
    try:
        samples = None
        if args.from_stream:
            usage, samples = read_host_session({}, root, "cursor", args.session, stream=args.from_stream)
        else:
            usage = _tokens(args.tokens, {})
        if "status" in usage:
            raise ValueError(usage["reason"])
        document = checkpoint_usage(root, args.session, tokens=usage, transcript_samples=samples, final=True)
    except (SchemaError, OSError, ValueError) as exc:
        print(f"session-usage failed: {exc}", file=sys.stderr)
        return 1
    print(session_summary(document))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
