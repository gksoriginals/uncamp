---
name: uncamp-memory-writer
description: Save reusable handling guidance for a project resource (any outcome) and lasting user-confirmed preferences as project Markdown.
---

# Write useful resource memory

Shared `.uncamp/memory/` is the cross-agent source of resource guidance. Task state already records this task's decision and outcome; memory records what the next agent should know to handle the same resource. Link unchanged guidance without rewriting it. One procedure can cover several independently recorded resources when their conditions and verification match. Write only when the reusable advice changes or is missing. It does not depend on a user correction or a keep.

**One note per resource.** List the catalogue first (`list_resource_guidance`; creation is refused without a current listing). If a note already covers the resource, read it and add or revise a `## Situation` with its hash instead of creating another file. Name new notes after the resource, such as `postgres.md` or `docker-build-cache.md`.

**Format.** `# Resource title`, one or two lines identifying it (what it is, where it lives, what creates it). Then one `## Situation` heading per case, each with prose covering:
- the researched recommendation (what to do, with the native procedure);
- the conditions that matter (consumers, data or recreation risk, what must be true);
- how a future task verifies it still applies;
- the user's actual words for any confirmed keep or approval preference. Never write a keep situation without the user's words asking to leave the resource after the task; a task request to start, check or show it is not a keep.

Generalize for the next agent: no task transcript, PIDs, one-off approvals or event dates. Values that change (IDs, sizes, dates, ports, tags, counts) go stale: describe how to find them and the condition that matters ("re-propose once it grows past what the current images need"), not this task's numbers. Write about the resource, never about uncamp or the agent's tools (what a tool accepts or refuses belongs in neither notes nor memory), your own agent session or harness configuration. A nested project keeps its own note for its own resource; refer to the other project's note instead of copying its text. A correction from the user supersedes the affected situation without touching unrelated ones or inventing confirmation. No frontmatter, metadata or separate index.

**Link it.** First record and verify each resource's decision and outcome. Then pass its `resource_id` in `resource_ids` to `save_resource_guidance`; the note is written and linked in one call. A write that includes undecided or unrecorded resources is rejected before changing the note. If an existing note applies, read it in this task and use `link_resource_guidance` when making the decision, or link it after the decision. Revise with the current read hash; re-read and reconcile on stale writes or collisions. Revision lists only when needed (`include_revisions: true`). For user-requested edits follow [internal editing](../uncamp/memory-editing.md).

Memory is guidance, verified each time; it never grants retirement permission. Missing MCP is an integration failure, not permission to read runtime internals or write another store. Use [presentation guidance](../uncamp/presentation.md) for summaries and the diagnostic footer.
