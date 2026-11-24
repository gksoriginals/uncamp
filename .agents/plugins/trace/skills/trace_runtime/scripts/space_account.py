#!/usr/bin/env python3
"""Report allocated size and free-space figures (moved ≠ freed)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.storage import account_after_trash, allocated_bytes, free_space_bytes  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True)
    parser.add_argument("--free-before", type=int, default=None)
    parser.add_argument("--free-after", type=int, default=None)
    args = parser.parse_args(argv)
    path = Path(args.path).expanduser()
    allocated = allocated_bytes(path)
    free_before = args.free_before if args.free_before is not None else free_space_bytes(path)
    payload = {
        "ok": True,
        "path": str(path),
        "allocated_bytes": allocated,
        "free_space_bytes": free_before,
    }
    if args.free_after is not None or args.free_before is not None:
        payload["account"] = account_after_trash(
            path_before=path,
            allocated_before=allocated,
            free_before=free_before if args.free_before is None else args.free_before,
            free_after=args.free_after,
        )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
