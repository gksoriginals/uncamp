---
name: uncamp
description: Analyze or clean leftover project runtime resources (servers, processes, containers, worktrees, build artifacts, previews), configure uncamp, or manage its Markdown guidance. Not for source-code cleanup or refactoring.
---

# Manage uncamp and project resources

Use the project resource tools for project operations; infer the intended project and current harness from runtime context. `enable_project_tracking` configures `codex`, `claude` or `cursor`; whole-agent installation is `npx uncamp install`. Respect opt-outs. Before project installation or review/cleanup, check whether the project already has a `.uncamp/` directory. Follow [session-end](../uncamp-session-end/SKILL.md), including its first-use proposal and wait when the directory is absent or MCP setup returns `first_use: true`. A clone with only `.uncamp/shared/` is still first use. Setup can leave memory empty. New installations may need a fresh agent session before tools/rules load; never claim an already-open chat has adopted them.

Empty records do not prove the project clean. Status requests remain read-only; follow session-end for project review/cleanup, hygienic-setup for setup effects, resources for requested inline tables, and memory-writer for reusable resource handling guidance. Reuse applicable context instead of repeated reads; list/read missing guidance as needed. Task state holds this task's decision and outcome; resource memory holds reusable guidance for any outcome. For requested resource-management edits follow [internal editing](memory-editing.md).

Change protections through `protect_project_paths` only on user instruction, preserving unrelated protections. To retire a note, inspect its exact path, obtain exact-path approval, check protected paths, git state and fingerprint, then use the agent's own native move to a recoverable Trash and report its absolute destination as `retired_to` to `record_action_verification`. If no recoverable Trash exists or the move fails, leave the file in place, report it and ask; never fall back to permanent deletion (rm -rf). Forgetting history additionally requires approval for the exact revision directory; clearing all memory requires approval for the exact memory directory. Never expand scope. `disable_project_tracking` disables wiring, preserving guidance and sessions.

Missing MCP means report integration failure; repair installation with `npx uncamp install`, never a substitute record store. Do not read runtime internals or interpret unsupported legacy formats. Use [presentation guidance](presentation.md) for native summaries and diagnostics.
