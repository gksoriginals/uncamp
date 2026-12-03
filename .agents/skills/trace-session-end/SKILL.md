---
name: trace-session-end
description: Use when you start a server, preview, watcher, container, simulator, or other background process, even briefly for a quick check, or run work that materially uses CPU, memory, or disk. Note it with Trace right after launch and check before replying, including side steps in unrelated tasks.
---

# Finish the task with Trace

When a step creates a lasting resource or uses significant capacity, track its exact identity and purpose. For a live process, call `trace_note_workload` with its PID in the same step as the launch, before you test, curl, or stop it, even when the launch is a quick side check. The first note opens the Trace session and returns its ID, so make that call even when session status is empty. Set `keep=true` only when the user explicitly asks to leave that workload running after the task; asking for its address, URL, or status is not a keep request. For other resources, track the native identity and its project lifecycle.

Before the final answer, check what this task started or changed. If there were no qualifying effects, finish normally. Otherwise use `trace_review_project`, read the `trace_get_project_guidance` catalogue, then fetch relevant items by ID. Check current project instructions, identity, ownership, consumers, and applicable keeps. Apply each keep to the exact workload requested.

Stop unkept task-owned workloads that are no longer needed using the project's native lifecycle. Recheck exact identity immediately before acting and verify the outcome. Leave baseline, shared, and uncertain resources alone. For an on-disk retirement, recheck protected paths and the fingerprint, and use macOS Trash. In default mode, get explicit approval for the exact retirement. In record-only mode report “Would retire” for a complete retirement decision and leave disk and tool-managed retirements pending.

Record verified actions with `trace_record_verified_outcome`, passing `workload_pid` for a noted process. If you opened a session, call `trace_finish_session` before replying to record its end. If Trace MCP is unavailable, report the integration failure. Use native tools for project actions.
