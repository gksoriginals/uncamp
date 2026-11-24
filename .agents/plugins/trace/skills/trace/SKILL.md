---
name: trace
description: Show or discuss the project's Item / Actions table with /trace, inspect an item's full memory, and compose revised instructions with the user.
---

# Trace Item / Actions

Use the project-local CLI from SessionStart. Never read `.trace/sessions` or `.trace/state` files; use `tracectl session-status` or `tracectl brief`.
When this session ends, Trace stops processes it started. If the user asks to keep a process running, note that workload for this session with `tracectl note-workload --session-id ID --file -` and `"keep": true`; use `tracectl prefs keep-workload` only for a request to always keep that kind. Background or `nohup` wording alone is not a keep request.
Do not read or explore Trace internals: `.trace/skills`, `.trace/hooks`, `.trace/bin`, `~/.*/skills/trace_runtime`, `.trace/sessions`, or `.trace/state`. For Trace context use only `tracectl brief`, `tracectl formats`, and `tracectl session-status` (`tracectl status` is the large app feed).
Run `tracectl items` to show the Item / Actions table. Use `tracectl items --help` for item history and review.
When the user revises an item, preserve the full instruction and conditions and record a new revision via the memory writer.
Use `tracectl formats memory` for inputs. An instruction edit does not run cleanup.
Honor project opt-out and the shared state of linked worktrees.
