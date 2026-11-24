---
name: trace-session-end
description: Review session-owned resources, restore project state, record outcomes, and use Trash only with approval.
---

# Trace session end

- Before your final reply, review resources this session created or changed and project-known dependencies using your work, project instructions, Item / Actions, and relevant documentation. A process-table diff does not cover every project resource.
- For an unfamiliar persistent resource, research its exact identity, scope, ownership, consumers, recreation cost, source of truth, and documented native lifecycle. Act only when ownership and identity are clear, the user has not asked to keep it, and the project mode permits removal. Recheck identity and current use, use the native method, then verify. If uncertain, leave it unchanged and report why.
- SessionEnd runs after your turn and handles eligible processes only. Record a process that may outlive the session with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`. Add `"keep": true` only when the user asks. Background wording is not a keep request.
- Before finishing, check `tracectl items --json` for the resources reviewed. If no exact entry exists, use the memory-writer skill to record its verified project-specific procedure and a separate `cleanup_outcome`, even when project docs already describe the method. See `trace_runtime/item-memory.md` and `trace_runtime/cleanup-records.md` for formats.
- Do not read Trace internals (`.trace/sessions`, `.trace/state`, installed `trace_runtime`). Use project-local `tracectl brief`, `tracectl formats`, and `tracectl session-status` with the session ID.
- Disk removal requires current consent or exact path-and-fingerprint approval, a fresh identity check, and macOS Trash. Protect never-touch paths. `record_only` forbids disk and tool-native removal. The user empties Trash.
- If ownership or consent is unclear, ask in the harness. Leave unconfigured or opted-out projects alone.
