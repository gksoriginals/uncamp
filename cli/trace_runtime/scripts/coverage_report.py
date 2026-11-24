#!/usr/bin/env python3
"""Print cue-to-run coverage summary for a project (ADR-0057)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.coverage_ledger import coverage_summary  # noqa: E402
from trace_runtime.project_root import trace_project_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    print(json.dumps(coverage_summary(root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
