---
name: trace-session-end
description: Use whenever your work starts something that keeps running or keeps holding CPU, memory, or disk after the command that launched it (for example a server or preview started for a quick check), including side steps in unrelated tasks. Note it with Trace right after launch, decide what happens to it when the work is done, and follow that decision before replying.
---

# Resources your work starts

You make the decisions; Trace remembers them per project and does the mechanics.

## Right after launch

Call `trace_note_workload` with the PID and what it is for in the same step as the launch, before you test, curl, or stop it. The first note opens the Trace session and returns its ID. For a resource that is not a process, track its exact identity yourself.

## Decide its end-of-task outcome now

Decide what should happen to the resource once the requirement is finished:

1. Read project memory: `trace_get_project_guidance` for the catalogue, then fetch the items that could cover this resource. If one covers it and its conditions still hold, follow it.
2. If none does, investigate: what started it (you, the user, or the project's own tooling), whether the user asked for it to stay, and what depends on it. Decide, then record the decision with `trace_record_project_guidance`: the situation, the outcome, its scope and conditions, and the evidence and sources you used.

**Never assume a keep.** A resource stays after the task only when the user explicitly asked for that, or a memory entry the user confirmed says so. Asking for its address, URL, port, or status is not a keep request; being useful, being a server, or being started by you does not count. Without one of those two, stop what your task started and leave alone what it did not start.

## Before your final answer

Follow each decision. Stop task-started processes that should not stay with `trace_stop_workload` or the project's native lifecycle; recheck the exact identity first and verify the process is gone. Leave kept ones running and say so. Leave pre-existing, shared, and uncertain resources alone. Files go only to the Trash through `trace_move_to_trash`; in default mode get the user's explicit approval for the exact path first, and in record-only mode report "Would retire" instead. Record each completed action with `trace_record_verified_outcome` (pass `workload_pid` for a noted process). If you opened a session, call `trace_finish_session`.

## When the user corrects you

If the user says to keep something, stop it, or handle it differently next time, revise the memory entry with `trace_record_project_guidance` (pass the latest `event_id` as `base_event_id`) and add the user's own words as a source starting with `user:`. That marks the entry as user-confirmed. Follow the revised entry from then on.

If Trace MCP is unavailable, report the integration failure and use native tools for project actions.
