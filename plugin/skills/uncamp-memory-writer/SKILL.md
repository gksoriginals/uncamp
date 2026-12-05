---
name: uncamp-memory-writer
description: Save reusable project resource guidance as natural-language Markdown, including lasting user preferences and corrections.
---

# Write useful project memory

Use uncamp MCP for memory operations. List notes with `uncamp_list_memory`, then read relevant ones with `uncamp_read_memory`. The agent judges relevance from the resource, situation, conditions and current project evidence; a filename is not proof of identity.

Write only reusable learning or lasting user preferences, not every task decision. Use `uncamp_write_memory` with a resource filename such as `postgres.md`, a descriptive `# Resource` title, a short natural-language description identifying the resource, and `## Situation` headings followed by natural-language recommendations. Put necessary scope, conditions, native procedures and source references in the prose. Preserve the user's actual words when they confirm a lasting keep. Use more descriptive filenames when similar resources coexist; reuse an existing relevant note instead of creating aliases. Do not require exact filename matches, add frontmatter or mandatory metadata fields, or maintain a separate index.

Pass no `expected_hash` for a new note, or the hash returned by reading the current note for an update. A collision or stale edit requires reading and reconciling; do not bypass it. Revisions are snapshotted automatically. User corrections supersede earlier guidance; preserve unrelated situations. Do not invent user confirmation or rewrite a confirmed preference to justify your own action.

Memory is context, never disk-retirement approval. If MCP is unavailable, report the integration failure; do not write another memory store or read runtime internals.

For visible activity updates, Markdown summaries, memory opening/editing and the temporary token footer, follow [presentation guidance](../uncamp/presentation.md). Reserve occasional 🏕️ updates for actual uncamp resource or memory operations, following that guidance.
