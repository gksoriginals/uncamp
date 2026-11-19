#!/usr/bin/env python3
"""Show the current Item / Action table without an agent call or modifying memory."""
import argparse
import json
from pathlib import Path
import sys
import types
root = Path(__file__).resolve().parents[2]
if (root / "trace-shared").is_dir():
    package = types.ModuleType("shared")
    package.__path__ = [str(root / "trace-shared")]
    sys.modules["shared"] = package
sys.path.insert(0, str(root))
from shared.items import current_items
from shared.memory import read_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    trace = args.project_root / ".trace"
    if (trace / "opt-out").exists():
        print("Trace is opted out for this project.")
        return 0
    try:
        source = trace / "memory"
        if not source.exists():
            source = trace / "memory.jsonl"
        items = current_items(read_events(source), project_root=args.project_root)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        print("| Item | Action |\n|---|---|")
        for item in items:
            def cell(value):
                return value.replace("|", "\\|").replace("\n", " ")
            print(f"| {cell(item['name'])} | {cell(item['action'])} |")
        if not items:
            print("No items recorded yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
