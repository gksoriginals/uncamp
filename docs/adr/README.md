# Architecture decision records

**Current agent interface:** [ADR-0094](0094-situation-based-shared-project-guidance.md) makes MCP the sole agent-invoked Trace interface. Current project resource guidance uses schema version 2: one exact resource identity with one or more situation recommendations. Every recommendation carries its situation, recommendation, scope, conditions, rechecks, evidence, and sources. See [ADR-0094](0094-situation-based-shared-project-guidance.md) and [the data contract](../../cli/trace_runtime/item-memory.md). Older records remain historical context only. Host lifecycle hooks call shared runtime code directly, and the native app retains its own `tracectl` contract.

This directory is the historical register of decisions and product pivots. It is **not** a queue of pending reviews, a list of current implementation instructions, or a plan to restore old work. Superseded records stay here so their context is not lost; they do not reinstate the behavior they describe.

## Current decision map

For current behavior, inspect source and start with the [implementation guide](../engineering.md). The [PRD](../prd.md) records product intent and can contain proposals that have not shipped. These ADRs preserve accepted decisions and history; implementation may have evolved, so check code before treating a record as current behavior:

- **Product boundary and locked rules:** [ADR-0002](0002-locked-product-decisions.md)
- **Skill, rule, hook and plugin install unit:** [ADR-0014](0014-v1-install-unit.md)
- **Canonical rules, hooks, generated bundles and shared modules:** [ADR-0089](0089-canonical-cross-host-rule-generation.md) governs the one policy source and host-rule drift checks; [ADR-0074](0074-one-hook-source-and-consolidated-shared-modules.md) governs hook and shared-module generation.
- **Parent workspace session starts:** [ADR-0093](0093-parent-session-process-baseline.md) captures process identities before the first eligible child project is attached.
- **Shared project guidance:** [ADR-0094](0094-situation-based-shared-project-guidance.md) keeps project memory shared across configured agents and organizes current guidance as situation-specific recommendations under each resource.
- **Compact session state and Claude project lifecycle hooks:** [ADR-0078](0078-compact-session-state-and-claude-project-hooks.md)
- **Trash, consent, attribution, and cleanup safety:** [ADR-0003](0003-attribution-and-cursor-pin.md), [ADR-0022](0022-review-first-agent-lifecycle.md), [ADR-0026](0026-no-in-app-restore.md), [ADR-0046](0046-mole-not-trace-cleanup.md) (Mole is not Trace’s cleanup backend)
- **Memory refresh, user instructions and item identity:** [ADR-0028](0028-memory-is-context-not-authority.md), [ADR-0029](0029-resource-behavior-changes-trigger-memory-updates.md), [ADR-0030](0030-automatic-memory-refresh-without-ask.md), [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0033](0033-one-current-row-per-item.md), [ADR-0041](0041-per-item-suppress.md), [ADR-0042](0042-preferences-and-trace-state.md) (preferences.json + durable `.trace/` protection; `.trace/tmp/` consent exception), [ADR-0043](0043-decision-reasoning-log.md) (historical; recommendations carry their own evidence and sources), [ADR-0044](0044-install-app-no-trash.md) (historical app install overwrite, superseded by ADR-0061), [ADR-0047](0047-unknown-kind-research-and-lock.md) (historical project research), [ADR-0048](0048-retire-worktree-assessor-scripts.md) (retire coded worktree assessor), [ADR-0049](0049-full-plugin-enact-loop.md) (Full plugin drain→enact), [ADR-0050](0050-product-shape-after-dogfood.md) (product shape after dogfood), [ADR-0051](0051-shared-trash-policy-and-host-plugins.md) (shared Trash policy + Codex/Claude plugins), [ADR-0052](0052-drain-worktree-local-rules.md) (safe drain, worktree helper, local rules), [ADR-0053](0053-find-rescue-consent-space-fingerprints.md) (find signals, rescue, exact consent, space accounting, deep fingerprints), [ADR-0054](0054-what-why-harness-chooses-how.md) (Trace what/why; harness chooses how, including cheap re-runs), [ADR-0055](0055-retire-ask-decide-later-assessor-evals.md) (retire Ask / Decide-later suite / assessor eval gold), [ADR-0056](0056-plugin-refresh-hook-dedupe-fingerprint-totals.md) (plugin refresh, one wake-up, fingerprint totals, worktree uniqueness), [ADR-0057](0057-coverage-ledger-trash-risk-harness-tools.md) (cue-to-run coverage, Trash only-copy risk, harness-owned tool cleanup), [ADR-0058](0058-harness-owned-consent-no-app-execute.md) (no app Execute Trash; harness consent), [ADR-0061](0061-trash-managed-trace-app-updates.md) (Trash the exact managed Trace app bundle on approved updates), [ADR-0066](0066-stable-resource-item-and-runtime-identities.md) (stable resource and runtime identities)
- **Host-owned session baseline and project-learned resource lifecycle:** [ADR-0084](0084-project-learned-resource-lifecycle.md) governs arbitrary project resources; [ADR-0088](0088-user-directed-baseline-resource-scope.md) limits baseline cleanup to task effects or exact user-directed changes; [ADR-0073](0073-hook-owned-session-lifecycle.md) retains process stop-by-default and queue handling. Named-tool ownership and fixed cache folders are superseded by [ADR-0071](0071-any-resource-no-hardcoded-judgment.md). Storage kind is recorded, not inferred ([ADR-0072](0072-recorded-storage-kind.md)).
- **Current Home and project lifecycle:** [ADR-0034](0034-project-discovery-and-retiring-run.md), [ADR-0038](0038-project-unconfigure-agent-modal-and-nested-discovery.md), [ADR-0039](0039-project-discovery-vs-full-mode.md) (historical Discovery vs Full; superseded by [ADR-0059](0059-collapse-discovery-full-record-only.md)), [ADR-0045](0045-full-mode-reconcile-hint.md) (reconcile hint on mode flip), [ADR-0059](0059-collapse-discovery-full-record-only.md) (default + optional record_only; signal-diff wake superseded by ADR-0064), [ADR-0060](0060-trace-cli-path-helper.md) (`tracectl` helper path; generated inventory facts superseded by ADR-0064), [ADR-0062](0062-unified-resource-insights-panel.md) (resource outcome content; corner presentation superseded by ADR-0065), [ADR-0063](0063-agent-invoked-resource-lifecycle-no-monitor.md) (harness-led checks, no monitor), [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md) (harness-owned discovery; optional signal helper), [ADR-0065](0065-home-projects-insights-settings-discoveries.md) (Projects / Insights Home switch; discoveries in Settings), [ADR-0066](0066-stable-resource-item-and-runtime-identities.md) (resource identity and setup review cues), [ADR-0067](0067-top-centered-home-navigation.md) (top-centered Projects / Insights control)
- **Current visual direction and agent identification:** [ADR-0035](0035-light-and-dark-mode-theme-system.md) (dynamic light/dark foundation), [ADR-0036](0036-modal-settings-sonar-icon-and-clean-chrome.md), [ADR-0037](0037-project-coding-agent-identification-and-logos.md), [ADR-0065](0065-home-projects-insights-settings-discoveries.md) (Home navigation and full-page insights), [ADR-0067](0067-top-centered-home-navigation.md) (navigation placement), and [ADR-0092](0092-ink-and-signal-color-system.md) (current Ink and Signal palette)
- **Insights presentation:** [ADR-0090](0090-insights-outcome-cards.md) supersedes the chart presentation with concise, gains-only outcome cards; the underlying evidence and eligibility rules remain unchanged.
- **Current compact UI pass:** [ADR-0091](0091-compact-project-detail.md) removes repeated project identity and the enclosing Item / Actions card while preserving the sidebar, actions, and safety confirmations. Its palette reference is superseded by ADR-0092.
- **Current color system:** [ADR-0092](0092-ink-and-signal-color-system.md) replaces the dull emerald-heavy theme with neutral Ink surfaces, cobalt interaction, and distinct semantic status colors.

The latest accepted record governs where it explicitly supersedes an earlier one. ADR-0088 limits pre-existing baseline review to exact user-directed changes and requires explicit user approval for removal. ADR-0087 preserves the earlier decision and its applicable safety checks. ADR-0089 governs generated cross-host instruction surfaces. This map is a navigation aid; the PRD and firm rules remain the current product contract. ADR-0037 states that all decisions are accepted and no open items remain. Accordingly, there are currently **no proposed or pending ADRs**.

## Archive

All numbered records are retained, including accepted, partially superseded, and fully superseded decisions. Read older records as history and follow their `Status` / `Supersedes` notes to reach current direction. They are intentionally not removed or replayed into the codebase.

### Early product and architecture decisions

- [ADR-0001: Shed to Trace](0001-shed-to-trace.md)
- [ADR-0002: Locked product decisions](0002-locked-product-decisions.md)
- [ADR-0003: Attribution before unknown, and Cursor pins are preferences](0003-attribution-and-cursor-pin.md)
- [ADR-0004: Skills first, not a plugin](0004-skills-not-a-plugin.md) — partially superseded by ADR-0014
- [ADR-0005: Dogfood ships complete loops](0005-m0-phases-complete-loops.md) — Execute deferral superseded by ADR-0006
- [ADR-0006: Full M0–M2 cut, then evals](0006-full-m0-m2-cut.md)
- [ADR-0007: Markdown memory and two skill invocation modes](0007-markdown-memory-and-skill-invocation.md)
- [ADR-0008: Full app vs menu bar](0008-full-app-vs-menubar.md) — menu bar option superseded by ADR-0012
- [ADR-0009: Git-aware worktree flow](0009-git-aware-worktree-flow.md)
- [ADR-0010: Report-only items](0010-report-only-channel.md)
- [ADR-0011: Top nav chrome and per-agent skill opt-in](0011-top-nav-and-per-agent-skills.md)
- [ADR-0012: No menu bar companion](0012-no-menu-bar-companion.md)
- [ADR-0013: Preserve the existing layout; fix spacing](0013-preserve-layout-fix-spacing.md) — information hierarchy superseded by ADR-0015
- [ADR-0014: v1 install unit](0014-v1-install-unit.md)

### App and interface evolution

- [ADR-0015: One activity Home](0015-unified-activity-home.md)
- [ADR-0016: Memory-led storage review and structured outcomes](0016-storage-lifecycle-records.md)
- [ADR-0017: Dashboard components](0017-dashboard-components.md) — Home direction superseded by ADR-0025/0027
- [ADR-0018: Show each UI fact once](0018-remove-redundant-ui-signals.md)
- [ADR-0019: Forest / Steel and activity-first Home](0019-forest-steel-and-activity-preview.md) — historical visual direction
- [ADR-0020: Luminous green atmosphere](0020-ambient-green-glow.md) — theme superseded by ADR-0035
- [ADR-0021: Brand and transparent chrome](0021-brand-and-transparent-chrome.md) — chrome superseded by ADR-0036
- [ADR-0022: Agent-led review and evidence-backed proposals](0022-review-first-agent-lifecycle.md)
- [ADR-0023: Home actions, decision bell, and Run access](0023-home-actions-and-run-permissions.md) — Run/Home direction superseded by ADR-0034
- [ADR-0024: Actions session cards](0024-actions-session-cards.md) — card layout superseded by ADR-0025/0027
- [ADR-0025: Two-column Actions cards](0025-home-rectangle-cards.md) — Home structure superseded by ADR-0027
- [ADR-0026: No in-app Restore action](0026-no-in-app-restore.md)
- [ADR-0027: Project resource cards on Home](0027-project-resource-cards.md) — Home structure superseded by ADR-0032/0034
- [ADR-0028: Memory is context, not authority](0028-memory-is-context-not-authority.md)
- [ADR-0029: Resource behavior changes trigger memory updates](0029-resource-behavior-changes-trigger-memory-updates.md)
- [ADR-0030: Automatic memory refresh without Ask](0030-automatic-memory-refresh-without-ask.md)
- [ADR-0031: Session-end resource accounting](0031-session-end-resource-accounting.md) — mandatory accounting flow superseded by ADR-0032
- [ADR-0032: Plain-language item instructions](0032-plain-language-item-instructions.md)
- [ADR-0033: One current row per item](0033-one-current-row-per-item.md)
- [ADR-0034: Project discovery and retiring Run](0034-project-discovery-and-retiring-run.md)
- [ADR-0035: Light and dark theme system](0035-light-and-dark-mode-theme-system.md)
- [ADR-0036: Modal settings and clean window chrome](0036-modal-settings-sonar-icon-and-clean-chrome.md)
- [ADR-0037: Project agent identification and logos](0037-project-coding-agent-identification-and-logos.md)
- [ADR-0038: Project unconfigure and nested discovery](0038-project-unconfigure-agent-modal-and-nested-discovery.md)
- [ADR-0039: Per-project Discovery vs Full mode](0039-project-discovery-vs-full-mode.md)
- [ADR-0046: Mole is not Trace’s cleanup backend](0046-mole-not-trace-cleanup.md)
- [ADR-0047: Unknown kinds — research, lock memory, reopen on conflict](0047-unknown-kind-research-and-lock.md)
- [ADR-0048: Retire coded worktree assessor / remove scripts](0048-retire-worktree-assessor-scripts.md)
- [ADR-0049: Full-mode plugin enact loop](0049-full-plugin-enact-loop.md)
- [ADR-0050: Product shape after dogfood](0050-product-shape-after-dogfood.md)
- [ADR-0051: Shared Trash policy + Codex/Claude plugin install](0051-shared-trash-policy-and-host-plugins.md)
- [ADR-0052: Safe hook drain, worktree Trash helper, local-mode rules](0052-drain-worktree-local-rules.md)
- [ADR-0053: Find signals, rescue, exact consent, space, deep fingerprints](0053-find-rescue-consent-space-fingerprints.md)
- [ADR-0054: Trace states what/why; the harness chooses how](0054-what-why-harness-chooses-how.md) — resource judgment extended by ADR-0071
- [ADR-0055: Retire Ask Trace, Decide-later suite, and assessor-era eval gold](0055-retire-ask-decide-later-assessor-evals.md)
- [ADR-0056: Plugin refresh, one wake-up source, fingerprint totals, worktree uniqueness](0056-plugin-refresh-hook-dedupe-fingerprint-totals.md)
- [ADR-0057: Cue-to-run coverage, Trash only-copy risk, harness-owned tool cleanup](0057-coverage-ledger-trash-risk-harness-tools.md)
- [ADR-0058: Harness-owned consent; no app Execute Trash](0058-harness-owned-consent-no-app-execute.md)
- [ADR-0059: Collapse Discovery/Full into default + optional record-only](0059-collapse-discovery-full-record-only.md)
- [ADR-0060: Thin `trace` CLI on PATH for wake helpers](0060-trace-cli-path-helper.md)
- [ADR-0061: Trash managed Trace app updates](0061-trash-managed-trace-app-updates.md)
- [ADR-0062: Project resource lifecycle and unified insights](0062-unified-resource-insights-panel.md)
- [ADR-0063: Agent-invoked resource lifecycle; no continuous monitor](0063-agent-invoked-resource-lifecycle-no-monitor.md)
- [ADR-0064: Harness-owned discovery and project-resource scope](0064-harness-owned-discovery-and-resource-scope.md)
- [ADR-0065: Home Projects / Insights and Settings discoveries](0065-home-projects-insights-settings-discoveries.md)
- [ADR-0066: Stable resource items and runtime identities](0066-stable-resource-item-and-runtime-identities.md)
- [ADR-0067: Top-centered Home navigation](0067-top-centered-home-navigation.md)
- [ADR-0068: Evidence-led resource charts](0068-evidence-led-resource-charts.md)
- [ADR-0069: Project-attributed impact insights](0069-project-attributed-impact-insights.md)
- [ADR-0070: One system, idle baseline, stop by default](0070-session-baseline-and-idle-mac.md)
- [ADR-0071: Any resource, no hardcoded judgment](0071-any-resource-no-hardcoded-judgment.md)
- [ADR-0072: Storage kind is recorded, not inferred](0072-recorded-storage-kind.md)
- [ADR-0073: Host hooks own the Trace session lifecycle](0073-hook-owned-session-lifecycle.md)
- [ADR-0074: One hook source and consolidated shared modules](0074-one-hook-source-and-consolidated-shared-modules.md)
- [ADR-0090: Insights outcome cards](0090-insights-outcome-cards.md)
- [ADR-0091: Compact project detail](0091-compact-project-detail.md)
- [ADR-0092: Ink and Signal color system](0092-ink-and-signal-color-system.md)
- [ADR-0093: Parent session process baseline](0093-parent-session-process-baseline.md)
- [ADR-0094: Situation-based shared project guidance](0094-situation-based-shared-project-guidance.md)
- [ADR-0076: Versioned CLI contract and cross-agent onboarding](0076-cli-contract-and-cross-agent-onboarding.md)
- [ADR-0077: App as a CLI contract surface](0077-app-as-cli-contract-surface.md)
- [ADR-0079: Separate canonical sources from skill packages](0079-canonical-source-layout.md)
- [ADR-0080: Name the always-on rule source `agent-rules/`](0080-agent-rules-directory-name.md)
- [ADR-0083: Lean session start](0083-lean-session-start.md)
- [ADR-0084: Project-learned resource lifecycle](0084-project-learned-resource-lifecycle.md)
- [ADR-0085: Measure Trace context exposure relative to host usage](0085-token-overhead-measurement.md)
- [ADR-0087: Baseline-first, evidence-backed resource retirement](0087-baseline-first-evidence-backed-retirement.md) — partial scope supersession in ADR-0088
## Adding a decision

Use the [template](template.md) when an architectural pivot needs a durable record. Add it to the archive list and current decision map only if it is current; mark its status and link any record it supersedes. Do not reopen or reimplement superseded work merely to make the index complete.

Firm rules and current requirements: [engineering.md](../engineering.md). Contributor and validation requirements: [AGENTS.md](../../AGENTS.md) and [agent-policy.md](../agent-policy.md).

- [ADR-0088: User-directed baseline resource scope](0088-user-directed-baseline-resource-scope.md)
- [ADR-0089: Generate host instructions from one policy source](0089-canonical-cross-host-rule-generation.md)
- [ADR-0090: Insights outcome cards](0090-insights-outcome-cards.md)
