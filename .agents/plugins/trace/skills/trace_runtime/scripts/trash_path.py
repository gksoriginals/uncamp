#!/usr/bin/env python3
"""Move a relative path to Trash with a scoped decision and fingerprint recheck."""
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
    parser.add_argument("--consent", "--user-consent", dest="user_consent", action="store_true",
                        help="The user explicitly authorized this exact operation")
    parser.add_argument("--research-evidence-id", action="append", default=[],
                        help="Evidence source for a researched lifecycle decision; repeatable")
    parser.add_argument("--decision-reasoning", default=None,
                        help="Why current research establishes that this exact resource can be retired")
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
    has_research = bool(args.research_evidence_id or args.decision_reasoning)
    if args.user_consent == has_research:
        print(json.dumps({"ok": False, "error": "provide either user consent or complete research evidence, not both"}))
        return 2
    if has_research and (not args.research_evidence_id or not (args.decision_reasoning or "").strip()):
        print(json.dumps({"ok": False, "error": "research authorization requires evidence ids and decision reasoning"}))
        return 2
    root = trace_project_root(args.project_root)
    if not skills_may_act(root):
        print(json.dumps({"ok": False, "error": "skills_may_act:false", "project_root": str(root)}))
        return 2
    rel = args.relative
    consent = [rel] if args.user_consent else []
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
            research_authorized=has_research,
            research_evidence_ids=args.research_evidence_id,
            decision_reasoning=args.decision_reasoning,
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
        authorization_basis="research" if has_research else "user",
        evidence_ids=args.research_evidence_id if has_research else None,
        decision_reasoning=args.decision_reasoning if has_research else None,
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
                "authorization_basis": ledger.get("authorization_basis"),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
