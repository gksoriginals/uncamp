# ADR 0038: Project Unconfigure with Memory Preservation, Agent Configuration Modal, and Nested Monorepo Discovery

- **Status:** Accepted
- **Date:** 2026-11-15
- **Deciders:** Product, Engineering

## Context

1. **Unconfiguring from Home**:
   Previously, once a project was tracked by Trace, there was no direct option on the Home screen to unconfigure it. When users decide to unconfigure a repository from Trace, they expect Trace to disable rules and hooks from the coding agents for that repository so coding agents stop running Trace, while preserving prior `.trace/memory/` history and event logs so past lessons and decisions are not lost.
2. **Selective Coding Agent Configuration**:
   When configuring a discovered candidate project, users need granular control over which coding agents are wired. Projects often use specific harnesses (e.g. Cursor only, or Claude Code + Codex). Wire rules and hooks strictly for the coding agents the user explicitly checks in a centered configuration modal.
3. **Nested & Monorepo Project Discovery (Finding `example-platform`)**:
   `ProjectDiscovery` previously only inspected depth-1 direct children of developer roots (`~/projects/*`). Group folders such as `~/projects/example/example-platform` or repos opened via Cursor workspace history were missed. Furthermore, monorepos structure heavy build artifacts inside subdirectories (e.g. `example-web/node_modules`, `example-mobile/node_modules`, `example-be/node_modules`).

## Decisions

1. **Unconfigure with Memory Preservation**:
   - Provide an ellipsis menu on each active project card in `HomeView` with "Unconfigure from Trace".
   - Confirm via a dialog explaining that Trace rules and hooks are removed from coding agents, while recorded memories in `.trace/memory` and git history remain preserved.
   - Execute targeted unwiring via `install_project.py --uninstall --project <path>` which removes rules and hooks from `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/trace.mdc`, etc., removes the project from active tracking, and leaves `.trace/memory/` untouched.
2. **Centered Configuration Modal with Agent Checklist**:
   - When clicking "Configure Trace…" on a discovered candidate project, present a centered modal overlay window (`ConfigureProjectModal`).
   - Display a checklist of coding agents (Cursor, Claude Code, Codex, Antigravity, Windsurf, Copilot) with vector brand logos, pre-checking detected harnesses.
   - Display selectable storage resources.
   - Upon submission, wire rules and hooks strictly for the designated agents (`--agents <agents>`).
3. **Multi-Depth & Monorepo Project Discovery**:
   - Recurse up to depth 3 under developer roots (`~/projects`, `~/code`, `~/Developer`, etc.), skipping heavy build artifacts and caches.
   - Inspect Cursor workspace history (`~/.cursor/projects`).
   - Check immediate subdirectories for monorepo packages (`*/node_modules`, `*/dist`, etc.) and provide fallback resource tracking for code repositories.
   - Guarantees repositories like `~/projects/example/example-platform` are discovered.

## Consequences

- Users can safely unconfigure and reconfigure repositories without losing historical memories.
- Coding agents are only activated when explicitly chosen by the user for that project.
- Grouped organization folders and monorepos are surfaced automatically.
