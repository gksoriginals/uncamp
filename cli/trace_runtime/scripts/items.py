#!/usr/bin/env python3
"""Read current situation-based project resource guidance."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.memory import current_items, read_events  # noqa: E402
from trace_runtime.project_root import trace_project_root  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    project = trace_project_root(args.project_root)
    trace = project / ".trace"
    if (trace / "opt-out").exists():
        print("Trace is opted out for this project.")
        return 0
    try:
        source = trace / "memory"
        if not source.exists():
            source = trace / "memory.jsonl"
        items = current_items(read_events(source), project_root=project)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        for item in items:
            print(f"{item['name']} ({item['location']})")
            for recommendation in item["recommendations"]:
                print(f"  Situation: {recommendation['situation']}")
                print(f"  Recommendation: {recommendation['recommendation']}")
        if not items:
            print("No resource guidance recorded yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
