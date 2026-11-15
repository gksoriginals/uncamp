# ADR-0037: Project Coding Agent Identification, Vector Logos, and Default Agent Scope

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi, Antigravity
- **Supersedes:** ADR-0014's blanket whole-agent installation of rules/hooks for all harnesses regardless of project usage; ADR-0035's plain-text agent badges

## Context

Different repositories and teams use different coding agents (e.g. Cursor, Claude Code, OpenAI Codex, Antigravity/Gemini, Windsurf, GitHub Copilot). Installing rules and hooks for all agents indiscriminately pollutes repositories with irrelevant configuration files (e.g. creating `CLAUDE.md` in a pure Cursor project, or `.cursor/rules` in a Claude Code project).

Furthermore:
1. Projects may use multiple coding agents concurrently (e.g. Cursor and Claude Code in the same codebase).
2. Modern developer interfaces use recognizable brand logo marks for coding agents rather than raw text strings.
3. Trace needs a clear separation between the "Default Coding Agent" (used by Trace for machine-wide background project discovery, disk scanning, and general Trace tasks) and the "Project-Specific Coding Agents" (which manage the storage lifecycle of individual repositories).

## Decision

1. **Per-Project Coding Agent Detection**:
   - `ProjectDiscovery.detectAgents(at: URL)` inspects candidate repositories for harness-specific evidence:
     - **Cursor**: `.cursor/`, `.cursorrules`, `.cursor/rules/`, `.cursor/settings.json`
     - **Claude Code**: `CLAUDE.md`, `.claude/`, `.claude.json`
     - **Codex**: `.codex/`, `AGENTS.md`, `codex.json`
     - **Antigravity**: `.agents/`, `antigravity.json`, `.gemini/`
     - **Windsurf**: `.windsurfrules`, `.codeium/`
     - **GitHub Copilot**: `.github/copilot-instructions.md`, `.copilot/`
   - When multiple coding agents are detected, Trace retains all of them as a set (`project.detectedAgents`).

2. **Scoped Configuration for Specific Detected Agents Only**:
   - During in-place project configuration (`configureDiscoveredProject`), Trace invokes `install_project.py --project <path> --agents <agents>`.
   - Rules and hooks are installed strictly for the project's detected agents (e.g. only `.cursor/rules` and `.cursor/hooks.json` for Cursor; only `CLAUDE.md` and `.claude/settings.local.json` for Claude).
   - If a repository has no prior agent files, it seeds configuration using the user's default coding agent.

3. **Official Coding Agent Brand Logos as Visual Icons**:
   - Replaced plain-text agent badges with scalable vector brand logos (`CodingAgentLogoView` and `AgentLogosRow`):
     - **Cursor**: Isometric 3D faceted titanium cube.
     - **Codex / OpenAI**: 6-petaled interlocking spiral vortex emblem.
     - **Claude Code**: Anthropic warm terracotta starburst sun.
     - **Antigravity / Gemini**: Google DeepMind 4-pointed radiant diamond star.
     - **Windsurf**: Dual cyan flowing wave chevrons.
     - **GitHub Copilot**: Purple robot visor emblem.
   - Used on Discovered Project cards (with tooltips), active Project cards, Setup cards, and Settings.

4. **Default Coding Agent Role**:
   - Designates the app's preferred agent as the **Default Coding Agent** for machine-wide discovery, background scanning, and general Trace maintenance.
   - Individual project cards and lifecycle tasks are governed by the project's own detected coding agents.

## Consequences

- Repositories remain hygienic and unpolluted by rules/hooks for agents they do not use.
- Multi-agent projects cleanly configure all applicable harnesses in a single step.
- The interface features recognizable visual logos matching modern developer tool conventions.
- All ADRs remain accepted with zero pending or open items.
