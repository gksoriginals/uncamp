---
name: trace-session-end
description: Restore the project idle baseline, retire evidence-backed obsolete resources, and record outcomes safely.
---

# Trace session end

At task completion (not interim/status replies), review task-created/changed resources and relevant project-known baseline resources using project docs and Item / Actions. A baseline resource is not presumed session-owned, but is not exempt from a bounded obsolete review. Do not scan the whole Mac; process diffs are incomplete.

Before retiring a pre-existing resource, establish exact identity/scope, purpose, supersession, current and cross-project consumers, source-of-truth/recreation risk, conditions and documented native lifecycle. Age is a cue, never authority. If current evidence proves it obsolete and unused, act natively and verify; otherwise leave it untouched and report what is unknown. Honor current mode, keeps, suppressions and protected paths.

SessionEnd handles eligible session-owned processes only. Note long-lived processes with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`; add `"keep": true` only on explicit request.

Use project-local `tracectl brief`, `formats` and `items --json`; avoid `--help` and never read runtime internals. Record scoped lifecycle evidence/decision in Item / Actions and every verified action as a separate `cleanup_outcome`, using the current `session-status` ID. If no exact instruction exists, add the researched procedure and outcome with memory-writer. Unknown impact stays unknown.

Filesystem retirement requires a scoped user instruction or complete evidence-backed decision, configured-project scope, exact fresh fingerprint, and macOS Trash. Never permanently delete or empty Trash. `record_only` blocks disk and tool-native retirement; eligible session-owned processes still stop at SessionEnd unless kept. Leave unconfigured/opted-out projects alone.
