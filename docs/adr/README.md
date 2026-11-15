# Decision records

Trace keeps one short record per pivot. The current plan that is not a firm rule can change; when it does, add a file here instead of silently rewriting history.

- [Template](template.md)
- [ADR-0001: Shed to Trace](0001-shed-to-trace.md)
- [ADR-0002: Locked product decisions](0002-locked-product-decisions.md)
- [ADR-0003: Attribution before unknown, and Cursor pins are preferences](0003-attribution-and-cursor-pin.md)
- [ADR-0004: Skills first, not a plugin](0004-skills-not-a-plugin.md)
- [ADR-0005: Dogfood ships complete loops — skills then native app](0005-m0-phases-complete-loops.md)
- [ADR-0006: Full M0–M2 cut, then evals](0006-full-m0-m2-cut.md) (supersedes ADR-0005’s Execute deferral)
- [ADR-0007: Markdown memory and two skill invocation modes](0007-markdown-memory-and-skill-invocation.md)
- [ADR-0008: Full app vs menu bar](0008-full-app-vs-menubar.md) (superseded by ADR-0012 for menu bar)
- [ADR-0009: Git-aware worktree flow (Trash + prune + repair)](0009-git-aware-worktree-flow.md)
- [ADR-0010: Report-only items use `trace-out/report.json`](0010-report-only-channel.md)
- [ADR-0011: Top nav chrome and per-agent skill opt-in](0011-top-nav-and-per-agent-skills.md)
- [ADR-0012: No menu bar companion](0012-no-menu-bar-companion.md)
- [ADR-0013: Preserve the existing layout; fix spacing](0013-preserve-layout-fix-spacing.md) (information hierarchy superseded by ADR-0015)
- [ADR-0014: v1 install is skills, rule, hooks, and a plugin bundle](0014-v1-install-unit.md)
- [ADR-0015: One activity Home](0015-unified-activity-home.md)
- [ADR-0016: Memory-led storage review and structured outcomes](0016-storage-lifecycle-records.md)
- [ADR-0017: Dashboard components](0017-dashboard-components.md)
- [ADR-0018: Show each UI fact once](0018-remove-redundant-ui-signals.md)
- [ADR-0019: Forest / Steel and activity-first Home](0019-forest-steel-and-activity-preview.md) — current UI and palette
- [ADR-0020: Luminous green atmosphere](0020-ambient-green-glow.md) — current visual treatment
- [ADR-0021: Brand and transparent chrome](0021-brand-and-transparent-chrome.md)
- [ADR-0022: Agent-led review and evidence-backed proposals](0022-review-first-agent-lifecycle.md)
- [ADR-0023: Home Actions, decision bell, and Run tool access](0023-home-actions-and-run-permissions.md) — bell, Run auto-allow; table face superseded by ADR-0025
- [ADR-0024: Actions session cards, latest-open, plain copy](0024-actions-session-cards.md) — session grouping + plain copy; table face superseded by ADR-0025
- [ADR-0025: Two-column Actions cards, status dock, squarish window](0025-home-rectangle-cards.md) — **visual language retained; Home information architecture superseded by ADR-0027**
- [ADR-0026: No in-app Restore action](0026-no-in-app-restore.md) — recovery is managed through macOS Trash
- [ADR-0027: Project resource cards on Home](0027-project-resource-cards.md) — project decisions and moved-to-Trash totals replace session cards
- [ADR-0028: Memory is context, not authority](0028-memory-is-context-not-authority.md) — current user intent takes precedence over remembered outcomes
- [ADR-0029: Resource behavior changes trigger memory updates](0029-resource-behavior-changes-trigger-memory-updates.md) — investigate and record behavior changes independently of hooks

Firm rules, and the rule that everything else is a current guess, live in [engineering.md](../engineering.md). Coding agents start at [AGENTS.md](../../AGENTS.md). The testing policy is [agent-policy.md](../agent-policy.md), and it is not copied into those files.

- [0030 — Automatic memory refresh without Ask](0030-automatic-memory-refresh-without-ask.md)
- [0031 — Session-end resource accounting](0031-session-end-resource-accounting.md)
- [0032 — Plain-language item instructions](0032-plain-language-item-instructions.md)
- [0033 — One current row per item](0033-one-current-row-per-item.md)
- [ADR-0034: Project discovery and retiring the Run button](0034-project-discovery-and-retiring-run.md)
- [ADR-0035: Developer neutral light and dark theme with glowing Dr Doom accents](0035-light-and-dark-mode-theme-system.md)
- [ADR-0036: Centered modal settings window, Sonar Scope icon, and clean window chrome](0036-modal-settings-sonar-icon-and-clean-chrome.md)
- [ADR-0037: Project coding agent identification, vector logos, and default agent scope](0037-project-coding-agent-identification-and-logos.md)
- [ADR-0038: Project unconfigure with memory preservation, agent configuration modal, and nested monorepo discovery](0038-project-unconfigure-agent-modal-and-nested-discovery.md)
