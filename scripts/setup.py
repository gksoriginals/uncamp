#!/usr/bin/env python3
"""Install or uninstall Trace for coding-agent hosts."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cli"))
from trace_runtime.setup import HOSTS, detect_hosts, install, uninstall


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--host", default="auto")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--purge-records", action="store_true")
    args = parser.parse_args()
    home = Path.home()
    if args.host == "all":
        hosts = list(HOSTS)
    elif args.host == "auto":
        hosts = [name for name, info in detect_hosts(home).items() if info["detected"] and not info["disabled"]]
    else:
        hosts = args.host.split(",")
    if set(hosts) - set(HOSTS):
        parser.error("unknown host")
    if args.purge_records and args.action != "uninstall":
        parser.error("--purge-records requires uninstall")
    try:
        actions = (install(hosts, home, dry_run=args.dry_run) if args.action == "install" else
                   uninstall(hosts, home, dry_run=args.dry_run, purge_records=args.purge_records))
    except (OSError, ValueError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"status": "error", "actions": [str(exc)]}))
        else:
            print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"status": "dry-run" if args.dry_run else ("installed" if args.action == "install" else "uninstalled"), "actions": actions}))
    else:
        print("\n".join(actions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
