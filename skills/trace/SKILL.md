---
name: trace
description: Show or discuss the project's Item / Actions table with /trace, inspect an item's full memory, and compose revised instructions with the user.
---

# Trace Item / Actions

Use the project-local CLI from SessionStart. Do not read Trace internals (`.trace/`, `~/.*/skills/trace_runtime`).
Workloads and keep requests: see the session-end skill (`tracectl note-workload`, `"keep": true`).
Run `tracectl items` to show the Item / Actions table. Use `tracectl items --review --item ID` only when decision reasoning is needed.
When the user revises an item, preserve the full instruction and conditions and record a new revision via the memory writer.
Use `tracectl formats memory` for inputs. An instruction edit does not run cleanup.
Honor project opt-out and the shared state of linked worktrees.
