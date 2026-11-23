#!/usr/bin/env python3
"""Show the current Item / Action table without an agent call or modifying memory."""
import argparse
import json
from pathlib import Path
import sys
import types
root = Path(__file__).resolve().parents[2]
shared = root / "trace-shared"
if not shared.is_dir() and (root.parent / "runtime" / "shared").is_dir():
    shared = root.parent / "runtime" / "shared"
if shared.is_dir():
    package = types.ModuleType("shared")
    package.__path__ = [str(shared)]
    sys.modules["shared"] = package
sys.path.insert(0, str(root))
from shared.memory import current_items, decisions_for_item, read_decisions, read_events
from shared.project_root import trace_project_root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--review",
        action="store_true",
        help="Print decision-log reasoning (`.trace/decision-log.jsonl`), not the Home table",
    )
    parser.add_argument(
        "--item",
        default=None,
        help="With --review, filter by what.id or location",
    )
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
    if args.review:
        if args.item:
            rows = decisions_for_item(
                project, what_id=args.item, location=args.item
            )
            if not rows:
                # Allow matching by current item name.
                match = next((i for i in items if i.get("name") == args.item or i.get("id") == args.item), None)
                if match:
                    rows = decisions_for_item(
                        project,
                        what_id=match.get("id"),
                        location=match.get("path"),
                    )
        else:
            rows = read_decisions(project)
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return 0
        if not rows:
            print("No decision reasoning logged yet (.trace/decision-log.jsonl).")
            return 0
        for row in rows:
            label = row.get("name") or row.get("what_id") or row.get("location") or "(item)"
            print(f"## {label}")
            if row.get("action"):
                print(f"Action: {row['action']}")
            if row.get("location"):
                print(f"Location: {row['location']}")
            meta = []
            if row.get("at"):
                meta.append(row["at"])
            if row.get("agent"):
                meta.append(row["agent"])
            if row.get("event_id"):
                meta.append(row["event_id"])
            if meta:
                print(" · ".join(meta))
            print()
            print(row.get("reasoning") or "")
            print()
            print("---")
            print()
        return 0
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
