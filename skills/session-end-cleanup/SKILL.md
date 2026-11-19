---
name: trace-session-end
description: Resolve project-work storage left by a task using current item instructions, record outcomes, and persist unanswered decisions for the app.
---

# Trace — session-end cleanup

Review the resources affected by this task while the context is fresh. Read their current item instructions and use the harness's judgment to inspect current consumers and conditions. Do not run a whole-project scan for ordinary task cleanup or use age and names as proof that an item is disposable.

## Project mode (required first step)

Read `.trace/preferences.json` (`mode`: `discovery` | `full`, plus `suppressed_items`). This applies to **all** Trace cleanup for the project—not only worktrees. Do not investigate, propose, or Trash suppressed locations/kinds (Home minus). Never propose or Trash anything under `.trace/` itself (durable prefs/memory, not regenerable output).

| Mode | What you do | Trash |
|---|---|---|
| **Discovery** (default) | Investigate, write/update Item / Actions rows, Decide-later for uncertainty | **Never.** No builds, caches, scratch, worktrees, or anything else. |
| **Full** | Same investigation; after explicit consent and fresh checks, may Trash | Allowed only with consent + safety recheck |

In Discovery, ending the session means the Item / Actions table and Decide-later reflect **project-work storage** you found—not Trace product/runtime plumbing (host skills, installed app, agent wiring) unless the task was explicitly about that install. Do not move files to Trash, call remove helpers, or run `git worktree remove` / `rm`. Prefer **kind-scoped** item memories (`what.location = category:<kind>`) when policy is shared across regenerable paths; only write path-scoped exceptions when an action differs.

Follow the user's approved action when its scope and conditions still hold **and** mode is Full, without repeating the consent question. Ask for a new choice when approval is missing, the user challenges the instruction, or conditions materially change. Save a clear correction as a new item instruction with its full caveats. A deferral updates the action; silence never authorizes removal.

## Linked worktrees (ADR-0009)

Candidates come from `git worktree list --porcelain` only. Assess with:

```bash
python3 <skills>/shared/scripts/assess_worktree.py --repo <primary-root> [--path <worktree>]
```

Map outcomes into Item / Actions or Decide-later (`merge-unknown`, `worktree-dirty`, `worktree-in-use`, `worktree-unique-ignored`). In Discovery, a `propose` result becomes an Item action such as “Would trash when Full / after consent” — never execute. In Full, after consent:

```bash
python3 <skills>/shared/scripts/remove_worktree.py --repo <primary-root> --path <worktree> --consent --macos-trash
```

Never `git worktree remove` or `rm`.

## Other resources (Full only)

Move authorized items to Trash only after protected-path and fresh identity checks. Record actual outcomes and evidence; preserve prior history. Do not claim savings from proposals. Inspect temporary verification outputs too, but let the harness choose its own task plan and tools—no completion ledger or mandatory accounting script.

Before ending, resolve affected items or leave their uncertainty explicit in item memory and Decide-later for the app's decision bell. Briefly tell the user what remains undecided. Hooks only enqueue hints; they do not perform this review or grant permission.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here; actual receipts follow [cleanup outcomes](../trace-shared/cleanup-records.md) ([source](../shared/cleanup-records.md)).
