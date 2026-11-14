---
name: trace-hygienic-setup
description: Use when project work first surfaces or materially changes a storage resource such as a build, environment, cache, container, worktree, model, or dataset. Review project memory and current dependencies, prevent avoidable copies, and record the decision without delaying normal coding work.
---

# Trace — hygienic setup

Prevent avoidable storage before it lands.

## When to use

Use during normal coding when a storage resource first surfaces or its role changes, and when an explicit Trace Run asks for a comprehensive project review. Examples are signals, not a fixed resource taxonomy or automatic cleanup triggers.

## Approach

1. Read relevant project memory and inspect the resource, its consumers and the current task. During ordinary coding, review the item that surfaced; do not block the task on a full-project scan. If coverage is incomplete, record the gap. An explicit app Run may investigate all selected project-work surfaces.
2. Let the harness choose what to inspect and whether a management practice needs fresh research. Use current authoritative sources where the answer can change. Do not repeat a search for unchanged, well-supported guidance. A resource may be worth keeping even when it looks disposable.
3. Prefer a suitable existing resource when that serves the project. Discuss redundant or superseded items and necessary new setup with the user, respecting prior approval for the exact item. Do not treat project memory as cleanup consent.
4. Record project paths, consumers, decisions, evidence and actual review coverage in project memory using the memory writer. A completed review with nothing to clean is a valid result; a partial review cannot claim completion. If a general procedure is supported by evidence, propose an abstract local cross-project skill for review. Never copy project-specific facts into that skill.
5. For cleanup, use the session-end skill and its action-time checks. Do not make cleanup decisions from folder names, age, size, or a universal recipe.

## Safety

- Explicit consent is required before removals and new installations unless the exact item/setup was already approved. Read-only inspection and necessary task outputs do not need another ask.
- Shared ≠ automatically delete or copy.
- Original datasets stay sources of truth.

## Keep routine work light

Use observed resource events and project context. Leave broad catch-up for an explicit Run or requested review. Do not install a timer or per-command hook to force inspection. This is scope control, not a token or time cap.
