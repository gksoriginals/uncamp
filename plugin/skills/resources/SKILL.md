---
name: resources
description: Show recorded uncamp resources as an inline Markdown table when the user asks or invokes the resources command. This is a read/review request, not cleanup authorization.
---

# Show recorded resources

Use `uncamp_get_status` for the configured project and current session. Present the returned records inline as a Markdown table: resource, recorded action/outcome and short evidence. Do not open a panel, browser or separate app. If the user asks for previous sessions, use `uncamp_get_status` with `include_previous_sessions: true` and label those rows as historical. Explain that records are not a complete project inventory or fresh live status. Empty records do not prove the project is clean.

This command does not execute cleanup or infer permission to retire anything. For actual project analysis or cleanup, follow the session-end skill and respect assessment scope, current identity, consumers, explicit keeps and exact-path Trash approval. For resource-management edits, open the relevant Markdown note in the coding agent's own internal editor through the uncamp presentation guidance. End with the temporary diagnostic footer, labeled as an estimate with its limits.
