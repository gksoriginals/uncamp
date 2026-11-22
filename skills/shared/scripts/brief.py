#!/usr/bin/env python3
"""One short entry point. Agents should run this instead of reading Trace source."""
from __future__ import annotations


BRIEF = """\
Trace is one system: storage, workloads, setup, health.
Goal: the Mac is back at its idle baseline when the session ends.
tracectl session-start --session-id ID --project-id ID [--caches FILE|-]
tracectl note-workload --session-id ID --file workloads.json
tracectl session-end --session-id ID [--caches FILE|-]
tracectl drain-hooks --project-root PATH
Disk deletions still need Trash and approval. Session-owned workloads stop by default.
Owned: noted tree/group, or not in the start baseline, started since session start, cwd under the project. Other new processes are candidates, not stops.
Cache JSON: {"cache_paths":["/absolute"]}. Keep-items stay. Token cost is reported, not capped.
"""


def main(argv: list[str] | None = None) -> int:
    del argv
    print(BRIEF.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
