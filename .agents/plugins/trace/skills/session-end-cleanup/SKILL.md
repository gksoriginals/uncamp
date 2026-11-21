---
name: trace-session-end
description: Resolve project-work storage left by a task using current item instructions, record outcomes, and persist unanswered decisions for the app.
---

# Trace — session-end cleanup

Trace is an installed skill/plugin like any other: the coding agent decides **when** to use it from the situation (session end, leftovers, storage work, user ask, project rule). Opening the agent alone does not force a run. Hooks only enqueue hints; they never clean up or start this skill.

**Configured projects only:** before any find/decide/enact, check `shared.project_scope.skills_may_act(project_root)` (indexed in `~/.trace/index.md` or local `.trace/preferences.json` with Trace configure). If false, stop — do not create `.trace/`, write memory, or enact cleanup.

## Find, then decide, then enact

1. **Find:** Look for Trace-relevant leftovers from this task and related project work—builds, caches, containers, images, apps/bundles, environments, worktrees, models, data, fixtures, scratch, and similar. Use the harness’s **own tools and project memories** (not only Trace `.trace/memory`). Search the project tree **and** evidenced related stores outside it when relevant. Do not treat age or folder names as proof something is disposable. Ordinary cleanup stays task- and evidence-scoped—not a blind whole-disk crawl.
2. **Decide:** Read **every** current Item / Action and its full instruction. For storage with **no usable kind/path memory**, research what it is, review this repo and evidence, then write and **lock** a kind-scoped instruction (ADR-0047)—path exception only when policy diverges. Follow locked instructions until conflict; reopen only on user correction, Decide-later resolution, safety failure, or changed dependents/recreation/source-of-truth. Figure out what to do—keep, reuse, ask, Decide-later, or (Full only, when the instruction authorizes it) Trash / other cleanup. Record revisions with `decision_reasoning`.
3. **Enact:** Carry out decided actions the same way the coding agent normally gets work done—whatever fit this harness and repo (tools, memories, checklists, scripts, research). Trace does not prescribe a rewriter, checklist schema, or fixed recipe; the agent chooses. Still respect Discovery/Full, fingerprints, and Trash-only rules.

## Project mode (required first step)

Read `.trace/preferences.json` (`mode`: `discovery` | `full`, plus `suppressed_items`). This applies to **all** Trace cleanup for the project—not only worktrees. Do not investigate, propose, or Trash suppressed locations/kinds (Home minus). Never propose or Trash anything under `.trace/` itself (durable prefs/memory, not regenerable output).

| Mode | What you do | Trash |
|---|---|---|
| **Discovery** (default) | Investigate, write/update Item / Actions rows, Decide-later for uncertainty | **Never.** No builds, caches, scratch, worktrees, containers, or anything else. |
| **Full** | Same investigation; **walk every current Item / Action** and follow instructions whose approval still holds; may Trash after authorized instruction + fresh checks | Allowed only with instruction/consent + safety recheck |

### Full: walk every decided action

When this skill runs and mode is **Full**, always re-read the full Item / Actions table (not only items touched this task). For each row: recheck evidence if needed, follow clear approvals without re-asking, ask or Decide-later when consent is missing or conditions changed. Recheck fingerprint/identity immediately before each Trash.

### Reconcile hint (Discovery → Full)

If `.trace/reconcile-hint.json` has `"status": "pending"`, treat it as an extra wake-up to run the Full walk above first, then mark the hint consumed (`shared.reconcile_hint.consume_reconcile`). **Mode flip alone is not Trash consent;** the Item instruction is.

In Discovery, ending the session means the Item / Actions table and Decide-later reflect **project-work storage** you found—not Trace product/runtime plumbing (host skills, installed app, agent wiring) unless the task was explicitly about that install. Do not move files to Trash, call remove helpers, or run `git worktree remove` / `rm`. Prefer **kind-scoped** item memories (`what.location = category:<kind>`) when policy is shared across regenerable paths; only write path-scoped exceptions when an action differs.

Follow the user's approved action when its scope and conditions still hold **and** mode is Full, without repeating the consent question. Ask for a new choice when approval is missing, the user challenges the instruction, or conditions materially change. Save a clear correction as a new item instruction with its full caveats, and include `decision_reasoning` on the recorded event so it lands in `.trace/decision-log.jsonl`. A deferral updates the action; silence never authorizes removal.

## Linked worktrees (enact only)

Worktrees are one kind among many: policy comes from locked Item / Actions (ADR-0047). There is no separate worktree assessor script. When a Full-mode instruction authorizes removing a linked worktree, enact with the harness the usual way: Trash (`shared.trash.move_to_trash` or macOS Trash) with fingerprint/consent checks, then `git worktree prune` as needed—never `git worktree remove` or permanent `rm` (ADR-0009 safety). Discovery never Trashes.

## Other resources (Full only)

Move authorized items to Trash only after protected-path and fresh identity checks. Record actual outcomes and evidence; preserve prior history. Do not claim savings from proposals. Inspect temporary verification outputs too, but let the harness choose its own task plan and tools—no completion ledger or mandatory accounting script.

Before ending, resolve affected items or leave their uncertainty explicit in item memory and Decide-later for the app's decision bell. Briefly tell the user what remains undecided. Hooks only enqueue hints; they do not perform this review or grant permission.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here; actual receipts follow [cleanup outcomes](../trace-shared/cleanup-records.md) ([source](../shared/cleanup-records.md)).
