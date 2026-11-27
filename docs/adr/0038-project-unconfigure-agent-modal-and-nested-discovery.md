# ADR 0038: Project Unconfigure with Memory Preservation, Coding Agent Configuration Modal, and Lightweight Discovery

- **Status:** Accepted
- **Date:** 2026-11-15
- **Deciders:** Product, Engineering

## Context

1. **Unconfiguring from Home**:
   Previously, once a project was tracked by Trace, there was no direct option on the Home screen to unconfigure it. When users decide to unconfigure a repository from Trace, they expect Trace to disable rules and hooks from the coding agents for that repository so coding agents stop running Trace, while preserving prior `.trace/memory/` history and event logs so past lessons and decisions are not lost.
2. **Selective Coding Agent Configuration**:
   When configuring a discovered candidate project, users need granular control over which coding agents are wired. Projects often use specific harnesses (e.g. Cursor only, or Claude Code + Codex). Wire rules and hooks strictly for the coding agents the user explicitly checks in a centered configuration modal.
3. **Lightweight Project & Agent Discovery (No Heavy Load)**:
   Project discovery must remain fast and lightweight. It should ONLY detect repository folders and the coding agents used for those projects (Cursor, Claude Code, Codex, Antigravity, Windsurf, Copilot). It must NOT perform heavy directory sizing, deep filesystem scans, or synthetic resource parsing.
4. **First-Run Delegation**:
   Configuring a project wires Trace rules and hooks for the project and selected coding agents. Everything else (inspecting actual build and cache storage, hygienic setup, composing plain-language instructions, and writing memory) happens naturally during the first run from the coding agent used for that project.
5. **Smooth Scrolling**:
   Card lists in `HomeView` use `LazyVStack` and avoid offscreen shadow compositing buffers so scrolling remains completely fluid at 60/120fps.

## Decisions

1. **Unconfigure with Memory Preservation**:
   - Provide an ellipsis menu on each active project card in `HomeView` with "Unconfigure from Trace".
   - Confirm via a dialog explaining that Trace rules and hooks are removed from coding agents, while recorded memories in `.trace/memory` and git history remain preserved.
   - Execute targeted unwiring via `install_project.py --uninstall --project <path>` which removes rules and hooks from `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/trace.mdc`, etc., removes the project from active tracking, and leaves `.trace/memory/` untouched.
2. **Centered Configuration Modal with Agent Checklist**:
   - When clicking "Configure Trace…" on a discovered candidate project, present a centered modal overlay window (`ConfigureProjectModal`).
   - Display a checklist of coding agents (Cursor, Claude Code, Codex, Antigravity, Windsurf, Copilot) with vector brand logos, pre-checking detected harnesses.
   - Upon submission, wire rules and hooks strictly for the designated agents (`--agents <agents>`).
   - Persisted project agents are the runtime allowlist for session hooks. Reconfiguration removes stale Trace registrations for unselected hosts, and the runtime allowlist prevents an old registration from opening, enqueueing, or completing a Trace session.
3. **Lightweight Discovery & Deferred First Run**:
   - Recursively search up to depth 3 under developer roots to find repositories without doing heavy storage calculations.
   - For each repo, detect the coding agents present and surface the card with its stack and agent badges.
   - Configuring wires Trace for those agents. The coding agent's first run handles real resource inspection and memory updates.
4. **Dismiss persists**:
   - Home **Dismiss** on an unconfigured discovery writes the canonical path into app `settings.optedOutProjects` immediately and filters discovery with canonical/case-insensitive matching.
   - An in-memory-only dismiss set is not allowed — relaunch must not resurrect dismissed cards.
   - Settings lists dismissed discoveries (opt-outs that are not selected roots) with **Restore**. Configuring a project clears that path's opt-out.

## Consequences

- Instantaneous, zero-lag project discovery without heavy disk load.
- Silky smooth scrolling on Home with `LazyVStack` and lightweight card rendering.
- Coding agents are only activated when explicitly chosen by the user for that project.
- The configured-agent list gates lifecycle hooks at runtime as well as determining installed project wiring. Legacy projects without an agent list retain allow-all behavior.
- Users can unconfigure and reconfigure repositories safely without losing historical memories.
