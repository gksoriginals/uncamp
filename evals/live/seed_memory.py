#!/usr/bin/env python3
"""Seed Trace project memory for a live-eval fixture (eval helper, not part of the plugin)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cli"))

from trace_runtime.memory import default_memory_dir, write_events_markdown  # noqa: E402
from trace_runtime.project_root import default_index_path, load_index, upsert_project  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--events", type=Path, required=True, help="JSON list of memory events")
    args = parser.parse_args(argv)
    root = args.project_root.expanduser().resolve()
    memory = default_memory_dir(root)
    index = default_index_path()
    registered = any(row["id"] == args.project_id for row in load_index(index)["projects"])
    if not registered:
        upsert_project(index, project_id=args.project_id, memory_dir=memory, roots=[str(root)])
    written = write_events_markdown(memory, json.loads(args.events.read_text(encoding="utf-8")))
    print(json.dumps({"ok": True, "written": len(written)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
