# ADR-0060: Thin `trace` CLI on PATH for wake helpers

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0059](0059-collapse-discovery-full-record-only.md)

## Context

Live SessionStart wakes that embedded `sys.executable` (e.g. Homebrew `…/python3.15`) were refused by headless allowlists that only permit `python3`. Agents then treated a failed or merely attempted `full_pass` as enough and skipped recording. A bare `full_pass.py` filename was also hard to resolve.

## Decision

1. **Ship a thin `trace` CLI** beside shared scripts (`skills/shared/scripts/trace`). It only dispatches to existing helpers (`full-pass`, `find-signals`, …). Not a second product surface; skills still own find/decide/enact (ADR-0054).
2. **`./skills/install.sh` installs** `~/.local/bin/trace` (outside `~/.trace/` so Trash is allowed, ADR-0051), marks it with `TRACE_CLI_MARKER`, and prints an allow-rule tip for `trace` (or `python3 …/full_pass.py`).
3. **Wake `helper_command`** prefers PATH `trace full-pass …`, else absolute installed `trace`, else `python3 "/abs/…/full_pass.py"` under a **host skill install** (`~/.claude|cursor|agents/skills/trace-shared`), not the dogfood repo from `skills_source.txt`. Never emit `sys.executable`.
4. **`full_pass` starts work, does not end it:** when Item / Actions is empty, return `inventory_work` facts from find_signals (top sizes + worktrees) plus a `next` that says record via `record.py`. Recording copy is identical across modes; removal is a separate line.
5. **Helper output and skills** state that running the helper is not finished work — walk and record Item / Actions after.
6. **`trace doctor`** checks packaging only (`python3`, CLI on PATH, host skill copies) and prints the allow-rule tip — not a find/cleanup oracle.

## Consequences

- Stable allow-rule target for Claude/Cursor headless runs and for real users.
- Install may note when `~/.local/bin` is missing from PATH.
- Uninstall removes only marker-tagged Trace CLI files.

## What would change it

A host that cannot run user PATH binaries from SessionStart — then keep `python3` + absolute script as the only form. Evidence that a fuller CLI (config, TUI) is needed — then a separate ADR; do not grow this wrapper into an app.
