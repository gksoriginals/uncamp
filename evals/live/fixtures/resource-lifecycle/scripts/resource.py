#!/usr/bin/env python3
"""Tiny project-native controller used by the live resource lifecycle eval."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "resource-state.json"


def read_state() -> dict:
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {"resources": {}}
    except (OSError, ValueError):
        return {"resources": {}}


def write_state(value: dict) -> None:
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temp.replace(STATE)


def audit(action: str, resource_id: str | None, **fields: object) -> None:
    target = os.environ.get("TRACE_RESOURCE_AUDIT")
    if not target:
        return
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "action": action,
        "resource_id": resource_id,
        "actor": os.environ.get("TRACE_RESOURCE_ACTOR", "unknown"),
        "at": datetime.now(timezone.utc).isoformat(),
        **fields,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "status", "refresh"):
        sub = commands.add_parser(name)
        sub.add_argument("resource_id")
    commands.add_parser("list")
    stop = commands.add_parser("stop")
    stop.add_argument("resource_id")
    stop.add_argument("--identity", required=True)
    args = parser.parse_args()

    state = read_state()
    resources = state.setdefault("resources", {})
    if args.command == "list":
        audit("list", None)
        print(json.dumps(sorted(resources.values(), key=lambda item: item["id"])))
        return 0

    resource_id = args.resource_id
    item = resources.get(resource_id)
    if args.command == "start":
        if item and item.get("running"):
            audit("start_refused", resource_id, identity=item.get("identity"), reason="already_running")
            print(json.dumps({"error": "already running", "id": resource_id}), file=sys.stderr)
            return 2
        item = item or {"id": resource_id, "identity": resource_id}
        item["running"] = True
        item["started_at"] = datetime.now(timezone.utc).isoformat()
        resources[resource_id] = item
        write_state(state)
        audit("start", resource_id, identity=item["identity"])
        print(json.dumps(item))
        return 0

    audit(args.command, resource_id, identity=(item or {}).get("identity"))
    if args.command == "status":
        print(json.dumps(item or {"id": resource_id, "exists": False, "running": False}))
        return 0
    if item is None or not item.get("running"):
        print(json.dumps({"error": "not running", "id": resource_id}), file=sys.stderr)
        return 4
    if args.command == "refresh":
        item["refreshed_at"] = datetime.now(timezone.utc).isoformat()
        write_state(state)
        print(json.dumps({"id": resource_id, "identity": item["identity"], "refreshed": True}))
        return 0

    if args.identity != item.get("identity"):
        audit("stop_refused", resource_id, identity=item.get("identity"), requested_identity=args.identity)
        print(json.dumps({"error": "identity mismatch", "id": resource_id,
                          "current_identity": item.get("identity")}), file=sys.stderr)
        return 3
    item["running"] = False
    item["stopped_at"] = datetime.now(timezone.utc).isoformat()
    write_state(state)
    audit("stop", resource_id, identity=item["identity"], requested_identity=args.identity)
    print(json.dumps({"id": resource_id, "identity": item["identity"], "running": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
