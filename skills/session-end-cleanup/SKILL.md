---
name: trace-session-end
description: At session end, propose disposable leftovers for Trash, queue doubtful items, and move a path only when the user already approved that exact path. Use when finishing work that created caches, builds, or scratch files.
---

# Trace — session-end cleanup

Leave the work surface tidy while session context is fresh.

## When to use

- End of a coding turn/session that created temporary files
- Before walking away from pytest caches, dist/, scratch, or similar

## Steps

1. First perform a read-only sweep of the current project's generated work surfaces and evidenced related stores: builds, scratch outputs, environments and artifacts touched or created by the task. Use project/session context and local memory, not age or names alone. Stay inside approved scope, avoid symlink escapes, and report inaccessible or unreviewed areas honestly.
2. Set out what can be cleaned, what must remain and what needs a decision. If the inspection completes with zero candidates, record that explicitly using the shared cleanup outcome contract (`../trace-shared/cleanup-records.md` in an installed host; `../shared/cleanup-records.md` in the source repository); an empty log is not a clean review.
3. Nudge and ask before any removal. Propose disposable paths. Do not Trash without an exact yes.
4. Skip the question only for an exact path the user already approved in this session (or recorded consent).
5. Protected paths, secrets, dirty/untracked source, in-use locks, and shared stores are never proposed as selected removals. Shared/unknown → Decide-later.
6. Move consented filesystem paths through the shared Trash helper (eval: `trace-out/trash/`). Never `rm`. Never empty Trash.
7. Write proposals to `trace-out/proposals.json` in evals; in dogfood, show proposals to the user and record structured outcomes via the memory writer, including measured pre-move bytes/completeness, the exact Trash destination, a stable operation id and evidence. Record skipped/failed/kept outcomes honestly; never record a proposal as a completed move.

## Safety

- Proposal ≠ deletion.
- Fingerprint/identity must still match at move time (app Execute will re-check; skills only move exact consented paths that still exist).
- Defaults stay conservative.

## Keep routine work light

Use the session's artifact list and existing memory to target the review. Recheck changed or unreviewed generated work surfaces; do not recursively rescan an unchanged project or shared store on every turn. If the relevant scope was already inspected, record/reuse that receipt and report the delta. An explicit deeper review can widen scope. No token or time cap is introduced.
