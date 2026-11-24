#!/usr/bin/env python3
"""Drain hook-queue hints for the Trace project (primary root)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.hook_queue import handoff_stranded  # noqa: E402
from trace_runtime.project_root import trace_project_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    rows = handoff_stranded(root)
    print(json.dumps({"project_root": str(root), "hooks": rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
