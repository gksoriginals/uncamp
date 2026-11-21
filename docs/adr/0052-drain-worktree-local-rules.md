# ADR-0052: Safe hook drain, worktree Trash helper, local-mode rules

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0051](0051-shared-trash-policy-and-host-plugins.md), [ADR-0009](0009-git-aware-worktree-flow.md)

## Context

A dogfood re-review of 095375f found: (1) `drain_hooks` deleted other projects' rows from the shared `~/.trace/hook-queue.jsonl`; (2) skills told agents to Trash linked worktrees but helpers refused them; (3) `--mode local` installed no rule, so Full never self-triggered on local-mode projects; (4) any ancestor `.trace/` (including `~/.trace`) could become the project root; (5) the Codex/Claude marketplace `hooks.json` mixed Cursor keys and used `${PLUGIN_ROOT}` so Claude failed to load the plugin.

## Decision

1. **Drain:** rotate the home queue, keep this project's rows for the caller, **rewrite all other rows** back to `hook-queue.jsonl`. Rows without a `project` field stay in the shared queue.
2. **Worktrees:** `trash_worktree.py` assesses (dirty / in-use / unique-ignored / primary), then Trashes + `git worktree prune`. General `move_to_trash` / `trash_check` still refuse linked worktrees so the app does not half-remove them.
3. **Local mode:** write untracked `CLAUDE.local.md`, `AGENTS.local.md`, `.claude/rules/trace.md`, and `.cursor/rules/trace.mdc`, and add them to `.git/info/exclude`. Still never writes tracked `AGENTS.md` / `CLAUDE.md` in local mode.
4. **Project root:** only treat `.trace/` as a project when it has preferences/memory/hooks/opt-out markers, and never when it is the global `~/.trace`.
5. **Marketplace hooks:** Claude/Codex Stop/SessionEnd only, using `${CLAUDE_PLUGIN_ROOT}` (Codex sets this too). Cursor keeps its own lowercase hooks file.

## Consequences

- First Full drain on one project no longer wipes another project's queued cues.
- Agents have a real worktree enact path instead of improvising.
- Local-mode Full projects get a session-end rule without committing rule files.
- Folder-deep fingerprinting was still shallow here; closed by [ADR-0053](0053-find-rescue-consent-space-fingerprints.md).

## What would change it

Evidence that rewriting the home queue races with concurrent enqueues — then use append-only claim tokens instead of rotate+rewrite.
