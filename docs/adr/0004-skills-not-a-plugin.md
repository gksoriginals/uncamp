# ADR-0004: Skills first, not a plugin

- **Status:** historical and superseded by [ADR-0014](0014-v1-install-unit.md) and [ADR-0094](0094-situation-based-shared-project-guidance.md). This record explains the earlier skills-only architecture; it is not current implementation guidance.
- **Date:** 2026-11-11
- **Deciders:** Gopi

## Context

The skills were still described as harness packages and hooks. Agent Skills, the format Claude Code, Cursor, and Codex load, is a portable skill directory, not a plugin and not an MCP server. Harness notes from Vercel, LangChain, and OpenAI say the same thing about how those skills actually get used: a model often skips a skill that is installed but not named. Vercel saw a skill go unused in 56% of runs. Explicit instructions raised use above 95%. Host session-end hooks, where they exist, have about 1–3 seconds. That is not enough time to do the cleanup or the write.

## Decision

Ship three portable skills in the Agent Skills format: hygienic setup, session-end cleanup, and the memory writer. They share one set of schemas, scripts, and safety rules. Install them into each host's own skills folder, for example with `npx skills add`. Whole-agent install and the per-project opt-out stay as [ADR-0002](0002-locked-product-decisions.md) locked them. A project that opted out does not get the instruction line below.

Add one line to each project's `AGENTS.md`, Cursor rule, or `CLAUDE.md` saying when to use the skills. The skill files alone are not the install.

Hooks are optional, opt-in, and per host. A hook is a stop or session-end hook. It only calls the same helper or queues work. It is not required for the skill to run. Write memory during the work or at the end of a turn, not only inside a hook.

At the time of this decision, Trace used versioned files without MCP. ADR-0094 replaces that boundary with MCP as the required agent interface for shared project guidance and memory writes.

## Consequences

This ADR records the earlier skills-only consequences. The current supported installation and MCP requirements are defined by ADR-0014 and ADR-0094.

## What would change it

A host that cannot load Agent Skills and cannot be told, in one project line, when to use them. Dogfood showing that versioned files cannot be written reliably, which would reopen a local protocol and not a plugin. A marketplace or team-policy requirement, which is the thin wrapper this record already allows.
