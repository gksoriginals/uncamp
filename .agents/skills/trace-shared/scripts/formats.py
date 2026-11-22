#!/usr/bin/env python3
"""Print the supported Trace input formats without exposing implementation files."""

FORMATS = '''Use the project-local tracectl path from SessionStart. Use its exact session ID,
or omit --session-id in a headless run and use the ID Trace prints. Never invent one.
Run from the project or pass --project-root PATH. Put JSON files and logs in .trace/tmp.
FILE|- means a JSON file path or - for stdin. Never pass inline JSON as an argument.

  tracectl brief [--session-id ID]
  tracectl session-start [--session-id ID] [--project-id ID] [--caches FILE|-]
  tracectl note-workload [--session-id ID] --file FILE|-
  tracectl session-end [--session-id ID] [--tokens FILE|-] [--caches FILE|-]
  tracectl full-pass [--project-root PATH]
  tracectl items [--project-root PATH] [--json]

Caches: {"cache_paths":["/absolute/path"]}
Tokens: {"input":12,"output":8,"total":20} (total optional when both counts are known).
Legacy Trace/session counts: {"trace":12,"session":20}. If unknown, omit --tokens.
Workload: {"pid":1234,"ppid":1100,"pgid":1234,"started_at":"Sat Nov 21 11:03:24 2026",
           "cwd":"/absolute/project","command":"/absolute/bin/serve","kind":"preview"}
Use the exact start time from ps lstart (LC_ALL=C, single spaces). pid, pgid and
started_at are required. cwd, command, ppid and the harness-chosen kind add evidence.
One object, a list, or {"workloads":[...]} is accepted. Use a dedicated group and
redirect stdin, stdout and stderr when launching (for example Python Popen with
start_new_session=True). Keep preferences use keep_workload_kinds in .trace/preferences.json.

  tracectl kind-upsert --id preview --title "Preview workloads" --symbol cpu
  tracectl record --project-root PATH --project-id ID --events FILE|-
Kinds are harness-chosen. category-upsert is an alias. Use category:preview as the
item location for a kind-scoped instruction. Use --help on kind-upsert for symbols.
Memory writer input is a JSON list or {"events":[...]}. Complete example:
[{"schema_version":1,"event_id":"instruction-1","event_type":"item_instruction",
  "what":{"id":"preview","kind":"preview","name":"Preview workloads","location":"category:preview"},
  "action":"Stop at session end","why":"Stop the preview that this session started.",
  "claim":"observed","agent":{"harness":"HOST","session_id":"ID"},"project":{"id":"PROJECT"},
  "created":{"at":"2026-11-21T11:03:24Z","source":"observed"},"correction_of":null,
  "can_go_when":"After the session ends","evidence_ids":["preview-launch"],
  "decision_reasoning":"The preview can be recreated and is not a source of truth."}]
For revisions, use a fresh event_id and set correction_of to the previous event_id.
Exact standing approvals use approvals: [{"path":"/absolute/path","fingerprint":"HASH"}].
A cleanup receipt uses the same envelope with event_type cleanup_outcome and e.g.
"cleanup":{"operation_id":"move-1","outcome":"moved","trash_destination":"/absolute/Trash/path"}.
For runtime stops, set what.location to runtime://KIND/PID and put the same identity
under what.runtime_identity and cleanup.runtime_identity. Use cleanup.outcome
stopped_default and an identity shaped as {"kind":"preview","id":"1234",
"started_at":"2026-11-21T11:03:24Z","executable":"/absolute/bin/serve"}.
'''

if __name__ == "__main__":
    print(FORMATS.strip())
