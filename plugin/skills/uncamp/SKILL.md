---
name: uncamp
description: Analyze or clean project resources, configure uncamp, show or edit Markdown guidance, or forget requested memories safely.
---

# Manage uncamp and project resources

Use the project resource tools for project operations; infer the intended project and current harness from runtime context. `uncamp_setup_project` configures `codex`, `claude` or `cursor`; whole-agent installation is `npx uncamp install`. Respect opt-outs. When the user asks to install uncamp for a project or review/clean up project resources, check whether that project has a `.uncamp/` directory. If it does not, treat this as the project's first review: consult relevant native harness memories when available, then use current project evidence to identify and research resources and show proposed actions inline for the user to choose. Do not perform cleanup until the user responds with an action decision and any required approval. Setup can leave memory empty. New installations may need a fresh agent session before tools/rules load; never claim an already-open chat has adopted them.

Empty records do not prove the project clean. Status requests remain read-only; follow session-end for project review/cleanup, hygienic-setup for setup effects, resources for requested inline tables, and memory-writer for reusable resource handling guidance. Reuse applicable context instead of repeated reads; list/read missing guidance as needed. Task state holds this task's decision and outcome; resource memory holds reusable guidance for any outcome. For requested resource-management edits follow [internal editing](memory-editing.md).

Change protections through `uncamp_set_protected_paths` only on user instruction, preserving unrelated protections. Forget notes by inspecting the exact path and moving it through checked Trash mechanics with exact approval. Forgetting history additionally requires approval for the returned revision directory; clearing all memory requires approval for the exact memory directory. Never expand scope. `uncamp_remove_project` disables wiring, preserving guidance and sessions.

Missing MCP means report integration failure; repair installation with `npx uncamp install`, never a substitute record store. Do not read runtime internals or interpret unsupported legacy formats. Use [presentation guidance](presentation.md) for native summaries and diagnostics.
