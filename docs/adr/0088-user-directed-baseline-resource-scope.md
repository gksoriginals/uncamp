# ADR-0088: User-directed baseline resource scope

- **Status:** accepted
- **Date:** 2026-11-26
- **Deciders:** Gopi
- **Related:** [ADR-0070](0070-session-baseline-and-idle-mac.md), [ADR-0084](0084-project-learned-resource-lifecycle.md), [ADR-0087](0087-baseline-first-evidence-backed-retirement.md)
- **Supersedes:** ADR-0087's routine review of pre-existing baseline resources and its authorization to retire resources on research alone (decisions 1–3, 6 and 8). Explicit approval was restored in commit `29a9e9a` and remains required here. Evidence, identity checks, native lifecycles, and SessionEnd process behavior continue to apply.

## Context

Trace's session-end review should restore the baseline for effects created or changed by the task. Resources already present at task start are not task-owned. A broad duty to investigate those resources would make routine cleanup spend effort on unrelated baseline state and could encourage action beyond the user's intended scope.

## Decision

1. **Scope cleanup to task effects.** At task completion, review persistent resources the task created or changed against project instructions, current Item / Actions and native lifecycle documentation.
2. **Baseline resources require exact user direction.** Leave a resource present in the task baseline alone unless the user explicitly directs Trace to change that exact resource. Do not start an obsolete-resource review of unrelated baseline resources.
3. **Research and approval remain separate.** For an explicitly directed change, establish exact identity, scope, purpose, supersession, current and cross-project consumers, source-of-truth and recreation risk, conditions, protections, and documented native lifecycle. Research supports a recommendation; removal still requires the user's explicit yes for that exact action and an identity recheck immediately before acting.
4. **Keep the native safety boundary.** Filesystem changes use macOS Trash, never permanent deletion or emptying Trash. Native project resources use their documented lifecycle. Unclear identity, consumers or lifecycle means no action. Eligible session-owned processes still stop at SessionEnd unless the user asks to keep them.
5. **Preview only directed work.** In `record_only`, an explicitly directed, fully researched change may be reported as “Would retire”; no disk or tool-native retirement occurs. Eligible SessionEnd process stops still apply.
6. **Evaluate both boundaries.** Tests must prove that task-created resources follow their documented lifecycle, baseline resources remain unchanged without exact user direction, and an explicitly directed change still requires exact approval and current identity verification. Shared consumers and incomplete evidence remain protected.

## Consequences

- The PRD, skills, host rules and app copy must distinguish task effects from pre-existing baseline resources.
- Current research, an old memory entry, an age cue or category membership cannot expand task scope or grant authorization.
- G2 and G8 should report user-directed baseline scenarios separately from task-created cleanup. A deterministic fixture alone does not prove live host behavior.
