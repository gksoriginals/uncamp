# Project resource guidance

Guidance is ordinary Markdown in `.uncamp/memory/<resource-name>.md`:

```markdown
# Postgres — compose service `db`

## When finishing a task that started the database

Leave it running between sessions.

The user explicitly said: “Keep postgres running, I use it across sessions.”
This applies to service `db` in this project's `compose.yaml`.
Recheck that it still serves that role.
```

Include a short natural-language description identifying the resource. Use descriptive filenames to distinguish similar resources and multiple situation headings when needed. Filename matching is a clue, not an identity check; no separate index or embedding store is required. Write important scope, conditions, sources and procedures naturally; do not manufacture metadata. A routine task decision is session state, not automatically a reusable note.

`list_resource_guidance` returns filenames, titles and situation headings. The agent selects and reads relevant notes using `read_resource_guidance`, then verifies current identity and conditions. `record_resource_identity` returns captured identity only. Reuse applicable guidance and catalogue data already in task context; fetch or refresh when missing, changed or uncertain. Host-native memories already supplied can guide discovery, without another required lookup or duplicate store.

`save_resource_guidance` takes the filename, Markdown and `expected_hash` (omitted for creation, current read hash for revision). Collision and stale writes fail. Atomic updates snapshot the previous text under `.history/<name>/<hash>.md`. `read_resource_guidance` returns current Markdown/path/hash, lists revision hashes only with `include_revisions: true`, and can read an exact `revision_hash`. There is no event log or correction graph. Natural-language user confirmations remain in the text; timestamps do not establish authority.

User corrections update the relevant situation. Recommendations never authorize disk retirement. Forgetting and clearing use exact-path inspected fingerprints and explicit approval through the shared Trash tool. Revisions require their own exact scope or clearing the entire approved memory directory. Existing legacy files are not interpreted or migrated.
