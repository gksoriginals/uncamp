#!/usr/bin/env python3
"""Print one Trace input contract at a time."""

import argparse

TOPICS = {
    "session": """\
tracectl session-status [--session-id ID]
tracectl session-usage --session ID (--from-stream FILE | --tokens FILE|-)
tracectl session-start [--session-id ID] [--caches FILE|-]
tracectl session-end [--session-id ID] [--tokens FILE|-] [--caches FILE|-] [--json]
Use the ID and project CLI from SessionStart. Stop checkpoints usage. SessionEnd closes.
Caches: {"cache_paths":["/absolute/path"]}
Host tokens: {"input":12,"output":8,"cached":4,"total":20}. Omit unavailable fields.
Full lifecycle reports support --json. Session-status is compact.
""",
    "workload": """\
tracectl note-workload --session-id ID --file FILE|- [--json]
{"pid":1234,"kind":"preview"}
Only pid is required; Trace reads the group and start time. One object, a list or {"workloads":[...]}.
Add "keep": true (optional "reason": "...") only if the user asks to keep that workload running.
Standing keep preferences use keep_workload_kinds only when the user wants that kind always kept.
""",
    "memory": """\
tracectl record --project-root PATH --project-id ID --events FILE|-
Complete situation-based instruction example:
[{"schema_version":2,"event_id":"guidance-1","event_type":"item_instruction",
  "what":{"id":"project-resource-1","kind":"resource","name":"The resource identified in this project","location":"runtime://resource/EXACT-ID",
          "runtime_identity":{"kind":"resource","id":"EXACT-ID"}},
  "recommendations":[{"situation":"After the session ends","recommendation":"Check whether the exact process is still needed.",
    "scope":"Only this runtime identity.","conditions":["The session has ended."],
    "rechecks":["Verify the PID, start time and executable immediately before action."],
    "evidence":"The project launch configuration created this process.","sources":["preview-launch"]}],
  "claim":"observed","agent":{"harness":"HOST","session_id":"ID"},"project":{"id":"PROJECT"},
  "created":{"at":"2026-11-21T11:03:24Z","source":"observed"},"correction_of":null}]
For revisions, set correction_of to the previous event ID and use a fresh event_id. Instructions require one or more complete recommendations. Outcome events retain their own version-1 receipt schema.
Use approvals: [{"path":"/absolute/path","fingerprint":"HASH"}] for exact standing approval.
""",
    "cleanup": """\
Record a cleanup_outcome with the memory envelope (formats memory), including non-empty why and can_go_when; action must be a concise one- or two-word label. Valid cleanup outcomes include moved, restored, kept, kept_always, skipped, failed, nothing_to_clean, tool_removed, stopped, stopped_default, and restarted.
For moved items, cleanup: {"operation_id":"move-1","outcome":"moved",
"trash_destination":"/absolute/Trash/path"}. Record verified actions only.
For runtime stops use what.location runtime://KIND/EXACT-ID and the same identity in
what.runtime_identity and cleanup.runtime_identity. The identity ID is the exact native
identifier or its stable canonical encoding. Use cleanup.outcome stopped for a verified
agent-performed native stop; stopped_default is for eligible processes Trace stops at
SessionEnd. Include a unique cleanup.operation_id.
For an explicit one-task keep, use cleanup: {"operation_id":"keep-1","outcome":"kept"}; keep runtime identity in what only. cleanup.runtime_identity is valid only for stopped, stopped_default, or restarted. Always set correction_of (null for a first event); never call record with empty input.
For processes, include PID, start time and executable path; other resource identities
use the fields their project-native documentation requires.
""",
    "review": """\
For an obsolete-resource review, record a coverage_receipt with review: {"status":"completed|partial|failed","inspected":["sources actually checked"],"unreviewed":["scope not checked"]}. A completed review requires an empty unreviewed list. Use shared evidence_ids to link the receipt, each candidate's cleanup_proposal or research-backed decision, verified cleanup_outcome, and any later correction/regret. A review alone or a proposal is not a decision; record the current evidence that establishes the lifecycle decision. User approval and research-backed decision are distinct bases. For reliable numeric impact only, add a resource_observation with scope, observed_at, native source, attribution, and readings (dimension, name, value, unit, optional qualifier). Do not turn unavailable or incomparable measurements into zero.
""",
    "items": """\
Use `trace_get_project_status` or `trace_review_project` for current project Item / Actions guidance.
Use `trace_get_project_guidance` to read the guidance catalogue, then fetch the items that apply by `item_ids`.
Use `trace_record_project_guidance` to write or compare-and-swap revise scoped guidance.
Each resource has an exact identity. Each recommendation contains situation, recommendation, scope,
conditions, rechecks, evidence, and sources. The agent checks applicability and chooses the native action.
""",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic", nargs="?", choices=TOPICS)
    args = parser.parse_args()
    if args.topic:  # Topic output stays lean; agents often read several topics in one session.
        print("FILE|- means a file in .trace/tmp or JSON on stdin.")
        print(TOPICS[args.topic].strip())
        return
    print("CLI JSON shapes and versioning: docs/cli-contract.md (schemas: trace_runtime.cli_contract.CLI_CONTRACT_SCHEMAS).")
    print("Use the project CLI. FILE|- means a file in .trace/tmp or JSON on stdin.")
    print("tracectl formats <" + "|".join(TOPICS) + ">")


if __name__ == "__main__":
    main()
