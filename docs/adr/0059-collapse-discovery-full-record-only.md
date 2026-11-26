# ADR-0059: Collapse Discovery/Full into default + optional record-only

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0053](0053-find-rescue-consent-space-fingerprints.md), [ADR-0058](0058-harness-owned-consent-no-app-execute.md)

> **Partial supersession:** SessionStart signal-diff wakes and automatic signal refresh in `full_pass` are superseded by [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md). Routine review of pre-existing baseline resources is narrowed by [ADR-0088](0088-user-directed-baseline-resource-scope.md); a user-directed removal still requires explicit approval. `record_only` previews complete, explicitly directed pre-existing changes and takes no action.

## Context

Live installed-product runs showed Discovery was read as “do nothing” (0/3 recorded). Full did not make agents run Trace on their own. Consent already gates every removal (exact path+fingerprint or this-turn yes; ADR-0053/0058). Discovery/Full therefore split the product into a confusing mode that blocked recording and duplicated “may remove” vs “must walk cues.”

## Decision

1. **One default behaviour:** always find, research, and record Item / Actions. Research informs the decision, but removal requires explicit user approval for the exact action. Cue/scheduling comes from hooks + SessionStart context + `find_signals --diff`, not from a mode named Full.
2. **Optional `record_only`:** per-project setting that forbids Trash/tool-native removal (shared/team repos), and previews complete, explicitly user-directed pre-existing changes. Built on the same refuse path as old Discovery; suppressions and never-touch remain.
3. **Migration:** `discovery` → `record_only`; `full` → `default`. New Configure writes `default`. App labels: “Record only” / “Clean up” (stored as `record_only` / `default`).
4. **ADR-0039** Discovery vs Full is superseded for product behaviour; keep the file as history.

## Consequences

- Skill/rule text drops Discovery/Full conditionals; positive “record what you find or create.”
- `allows_cleanup` is false only for `record_only`.
- Trash reason code is `record-only` (was `discovery-only`).
- Standing approvals live on `item_instruction.approvals` and round-trip through markdown frontmatter; `consent_check` loads them from memory by default.
- Live scenarios retarget modes; SessionStart adapters call shared `wake.assess_project_wake` and emit dual Claude/Cursor JSON shapes when cues, cheap signal diffs, or a first-run empty Item / Actions table need attention (Codex/Antigravity wake still enqueue-only until those hosts expose an equivalent).
- Missing `find-signals.json` writes a baseline without waking; SessionStart uses `profile=cheap` (worktrees/lockfiles only); `full_pass` refreshes with `profile=full`. Standing approvals load only from `current_items` heads.
- Wake copy states why it fired and one thin-helper command (packaging; prefer `tracectl full-pass`, else `python3` + absolute script — never `sys.executable` or macOS `/usr/bin/trace`; ADR-0060). First-run inventory is skill-led: wake says it is not about the current edit and that Trace does not prescribe folder names; session-end / trace-hygienic-setup instruct the harness to find existing storage freely (ADR-0054). Running the helper is not finished work.
- Cheap lockfile discovery uses `git ls-files` plus top-level lockfile basenames — no tree walk and no per-ecosystem skip list.

## What would change it

Evidence that a third posture is needed (e.g. “propose only, never record without ask”) — then add a named setting, not a return of Discovery/Full as dual modes.
