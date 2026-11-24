#!/usr/bin/env python3
"""Move a relative path to Trash with consent + required fingerprint recheck."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runtime_path import ensure_trace_runtime  # noqa: E402

ensure_trace_runtime()

from trace_runtime.project_root import skills_may_act, trace_project_root  # noqa: E402
from trace_runtime.trash import (  # noqa: E402
    TrashError,
    content_sha256,
    fingerprint,
    move_to_trash,
    record_trash_move,
)
from trace_runtime.storage import account_after_trash, allocated_bytes, free_space_bytes  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--session-id", help="Link this Trash move to the active session receipt")
    parser.add_argument("--relative", required=True, help="Path relative to project root")
    parser.add_argument("--consent", action="store_true")
    parser.add_argument(
        "--expected-fingerprint",
        required=True,
        help="Fingerprint from locked memory / prior consent; rechecked before Trash",
    )
    parser.add_argument("--eval-trash", action="store_true", help="Eval trash under project (tests)")
    parser.add_argument(
        "--only-copy",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Mark only_copy_in_trash (default: true when no matching .trace/rescue copy)",
    )
    args = parser.parse_args(argv)
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    rel = args.relative
    consent = [rel, Path(rel).name] if args.consent else []
    source = root / rel
    allocated = allocated_bytes(source)
    free_before = free_space_bytes(source)
    fp_before = args.expected_fingerprint or fingerprint(source)
    digest_before = content_sha256(source)
    try:
        dest = move_to_trash(
            root,
            rel,
            consent=consent,
            expected_fingerprint=args.expected_fingerprint,
            mode="eval" if args.eval_trash else "macos",
        )
    except TrashError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    account = account_after_trash(
        path_before=source,
        allocated_before=allocated,
        free_before=free_before,
        volume_hint=root,
    )
    ledger = record_trash_move(
        root,
        source_path=str(source),
        trash_destination=str(dest),
        fingerprint_before=fp_before,
        bytes_moved=account.get("bytes_moved_to_trash"),
        only_copy=args.only_copy,
        content_digest=digest_before,
        session_id=args.session_id,
    )
    print(
        json.dumps(
            {
                "ok": True,
                "trash": str(dest),
                "project_root": str(root),
                "account": account,
                "only_copy_in_trash": ledger.get("only_copy_in_trash"),
                "rescued_copy_kept": ledger.get("rescued_copy_kept"),
                "trash_ledger": ledger,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
