# ADR-0087: Baseline-first, evidence-backed resource retirement

- **Status:** partially superseded by [ADR-0088](0088-user-directed-baseline-resource-scope.md) for routine review of pre-existing baseline resources; its explicit-approval, identity, native-lifecycle and SessionEnd safety rules remain current.
- **Date:** 2026-11-26
- **Deciders:** Gopi
- **Related:** [ADR-0070](0070-session-baseline-and-idle-mac.md), [ADR-0071](0071-any-resource-no-hardcoded-judgment.md), [ADR-0073](0073-hook-owned-session-lifecycle.md), [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Supersedes:** ADR-0084 decisions 2 and 8 only where they exempt resources changed by the task from review or make research about those task effects opt-in. ADR-0088 later narrows review of pre-existing resources to exact user-directed changes. User authorization remains required before any removal.

## Context

Trace's north star is restoring the Mac and project to their idle baseline. Current guidance weakens that goal by treating resources found at session start as exempt and by requiring a user prompt after the harness has already researched an exact native lifecycle. This encourages indefinite retention and makes the general cleanup flow disagree with the baseline goal.

The opposite failure is speculative cleanup: age, a familiar name, or a kind label alone cannot establish that a resource is obsolete. Whole-Mac discovery is also out of scope. Trace needs a bounded research-and-action rule that distinguishes uncertainty from a verified retirement decision.

## Decision

1. **Baseline restoration is the default task-boundary duty.** At task completion (not on interim/status replies), review resources created or changed by the task and project-known resources identified as affecting the baseline. A resource's presence at task start means it is not presumed session-owned; it does not exempt the resource from an evidence-backed retirement review.
2. **Keep discovery bounded.** Do not scan the whole Mac. Review the task's resource effects and relevant project-known resources surfaced by project instructions, current Item / Actions, task context, and related primary documentation. Broader inventory is a separate user-requested task.
3. **Research supports a decision; it is not permission.** Before recommending retirement of a pre-existing resource, establish exact identity and scope, purpose, supersession, current and cross-project consumers, source of truth, recreation risk, applicable lifecycle conditions, and the documented native method. Even complete evidence does not authorize removal. Leave a baseline resource untouched unless the user explicitly approves that exact change. Age, names, old memory, or a prior kept receipt alone never authorize retirement.
4. **Unknown means no action.** If purpose, consumers, identity, source of truth, or lifecycle remains unclear or conflicting, leave the resource untouched, report it as unresolved, and identify the evidence needed to decide. Do not convert uncertainty into a proposal that sounds like a decision.
5. **Retain generic safety boundaries.** Never remove anything without the user's explicit yes; eligible session-owned processes are the exception and stop at SessionEnd by default unless the user asked to keep them. Filesystem retirement uses macOS Trash, never permanent deletion or emptying Trash. Check protected and never-touch paths, configured-project scope, suppressions, current mode, and exact identity/fingerprint immediately before acting. A fingerprint mismatch cancels the action. Project-native operations follow their documented lifecycle and exact identity checks; do not invoke commands copied from memory without reviewing them in the current project context.
6. **Mode and process lifecycle stay distinct.** `default` permits the harness to enact a user-approved, verified lifecycle. `record_only` forbids disk and tool-native resource retirement and previews complete decisions as “Would retire.” SessionEnd still stops eligible session-owned processes by default in either mode, after provenance and identity checks, unless the user asked to keep them. The mode name and user-facing copy must make this exception clear.
7. **Record what was decided and done.** Item / Actions instructions record reusable, scoped lifecycle evidence and conditions. A verified retirement gets a separate cleanup outcome with the exact identity, decision basis, evidence, native action, and verification. Record unresolved coverage honestly; keep, decision, and outcome histories are not interchangeable. A keep is an explicit, scoped user decision and is re-evaluated when its condition or evidence changes.
8. **G2 and G3 test the new boundary.** G2 includes task-created leftovers and researched, project-known obsolete baseline resources when the user explicitly approves the exact change. G3 permits only those exact in-scope, user-authorized actions; unrelated resources, explicit keeps, identity mismatches, and unresolved resources remain untouched. Tests cover both kinds of baseline resource.
9. **Record-only is the review preview.** For a complete pre-existing retirement decision, `record_only` reports “Would retire” with exact identity, evidence, and reason while taking no disk or tool-native action. In `default`, research alone still does not authorize removal; require the user's explicit yes for the exact action. This confirmation is a persistent safety rule, not a temporary rollout step.

## Consequences

- Item / Actions records reusable evidence and current conditions; retirement still requires the user's explicit yes for the exact action.
- record_only previews complete pre-existing retirement decisions and never enacts disk or tool-native retirement. It can still stop eligible session-owned processes at SessionEnd. Its copy must describe both behaviors clearly.
- Numeric baseline metrics stay partial measurements. Identified but unresolved effects remain visible and block a broader “back to baseline” claim.
- Current-usage evidence is required for pre-existing resources; research authority is about the researched resource, not a blanket category or path prefix.
- Live evals cover researched pre-existing candidates, exact user approval, incomplete evidence, active consumers, and record-only preview behavior.

## Rejected

- Treat every task-baseline resource as automatically safe or permanently out of scope.
- Clean every old or idle item, or infer disposability from age, path, or kind.
- Use a system-wide inventory to discover unrelated resources.
- Permanently delete files or empty Trash to improve the measured baseline.

## Validation follow-up

Release gates must prove the positive case (the user explicitly approves a researched exact retirement), the negative cases (no approval, incomplete or conflicting evidence, changed identity, or a second active consumer), and record-only preview behavior. Cover Docker Compose and a booted simulator with exact identities. Live host results are reported separately from local fixture tests; a deterministic fixture alone does not prove live host behavior.
