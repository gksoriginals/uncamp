# Trace

@AGENTS.md

@docs/agent-policy.md

<!-- trace-rule:start -->
## Trace

Use Trace's hygienic setup, session-end cleanup and memory writer during project-work resource changes, including storage, workloads and setup. Linked worktrees share the primary checkout's `.trace/`. Always find, decide, and record what you find or create as Item / Actions — that is the work. Read `.trace/preferences.json`: `default` stops session-owned workloads unless a keep preference says otherwise; disk Trash still needs a yes or exact path+fingerprint; `record_only` never Trashes. Read `tracectl brief` instead of Trace source. Drain hook/reconcile cues, walk locked Item / Actions, and enact clear approvals (Trash, prune, replace, consolidate, or harness-chosen tool-native steps—not Trash-only). Honor suppressed items; never act on paths under `.trace/` itself. Ask in the coding harness when unsure; update locked memory; do not rely on Decide-later. Emptying macOS Trash is the user's job. Use /trace for the Item / Actions table. Preserve history, evidence, protected paths, and fingerprint rechecks. Hooks only enqueue; session start/end must not leave cues unconsumed. The harness chooses discovery and action tools; Trace helpers are optional facts or shared safety/recordkeeping boundaries, not resource managers.
<!-- trace-rule:end -->
