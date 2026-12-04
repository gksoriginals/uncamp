---
name: uncamp-session-end
description: Use whenever your work starts something that keeps running or keeps holding CPU, memory, or disk after the command that launched it (for example a server or preview started for a quick check), including side steps in unrelated tasks. Note it with uncamp right after launch, decide what happens to it when the work is done, and follow that decision before replying.
---

# Resources your work starts

You make the decisions; uncamp remembers them per project and does the mechanics.

## Right after launch

Call `uncamp_note_workload` in the same step as the launch, before you test, curl, or stop it. Pass the PID, or the port it listens on if you don't know the PID. The first note opens the uncamp session and returns its ID. **Read the response:** if `saved_memory` or `detail` says a saved entry covers this resource (for example "user confirmed keep for this resource"), that is what the user told uncamp earlier; follow it unless the user says otherwise now, and do not decide from scratch. For a resource that is not a process, track its exact identity yourself.

## Decide its end-of-task outcome and record it

Every noted resource needs a recorded decision, `stop` or `keep`, or `uncamp_finish_session` will not close the session.

1. Follow saved memory first. The note's response already lists the entry that matches this resource (same port, command or kind); also read project memory with `uncamp_get_project_guidance` for anything it missed. If an entry covers this resource and its conditions still hold, follow it and pass its `memory_event_id` to `uncamp_record_resource_decision`. uncamp refuses a decision that contradicts an entry the user confirmed, unless you pass the user's new words as a `user:` source.
2. If none does, investigate: what started it (you, the user, or the project's own tooling), whether the user asked for it to stay, and what depends on it. Then call `uncamp_record_resource_decision` with the decision, what the resource is, your reason, and your sources.

**Never assume a keep.** A resource stays after the task only when the user explicitly asked for that (pass their words as a source starting with `user:`), or a memory entry the user confirmed says so. Asking for its address, URL, port, or status is not a keep request; being useful, being a server, or being started by you does not count. Without one of those two, the decision is `stop`. Leave alone what your task did not start.

**A request to see it running is not a keep.** Asking you to show, demo, or check something while you work is a request for the task, and it ends with the task. Only a request to leave something running after the task is done is a keep. If you think the user may want a resource left running but they did not clearly say so, do not decide for them: before your final answer, ask them in plain words whether to leave it running or stop it. Record `keep` only when their answer says to leave it running, and pass that answer, in their words, as the `user:` source. Record `stop` when they say to stop it, and also when they have not answered. Do not quote an earlier request as a keep unless it was itself a request to leave it running afterwards.

## Before your final answer

Follow each decision. Stop task-started processes whose decision is `stop` with `uncamp_stop_workload` or the project's native lifecycle; recheck the exact identity first and verify the process is gone. Leave kept ones running and say so. Leave pre-existing, shared, and uncertain resources alone. Files go only to the Trash through `uncamp_move_to_trash`; in default mode get the user's explicit approval for the exact path first, and in record-only mode report "Would retire" instead. Then call `uncamp_finish_session`. If it refuses, record the decisions it lists and call it again.

## When the user corrects you

If the user says to keep something, stop it, or handle it differently next time, call `uncamp_record_resource_decision` again for that resource with the new decision and the user's own words as a `user:` source. That revises the memory entry, and uncamp follows the revised entry from then on.

If uncamp MCP is unavailable, report the integration failure and use native tools for project actions.
