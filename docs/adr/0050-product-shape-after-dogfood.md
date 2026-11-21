# ADR-0050: Product shape after dogfood

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0049](0049-full-plugin-enact-loop.md)

## Context

Local dogfood is done. Product shaping still needed: install as one unit (including Cursor local plugin), a reliable Full wake-up that drains cues, required fingerprint on Trash CLI, Decide-later demoted to deferred notes, and docs aligned with shipped behavior. Python remains the plugin language.

## Decision

1. **`full_pass.py`** is the Full wake-up CLI: drain hooks, peek reconcile hint, list Item / Actions. It does not enact; the agent walks and enacts. Session-end must call it when cues exist.
2. **`trash_path.py`** requires `--expected-fingerprint` and refuses when `skills_may_act` is false (no silent fingerprint self-match).
3. **`install.sh`** installs/uninstalls host skills, `trace-shared`, and the Cursor local plugin under `~/.cursor/plugins/local/trace`. Project rule/hooks stay via `install_project.py`.
4. **Uncertainty UX:** ask in the coding harness first; Decide-later / the app bell are deferred notes only.
5. **Docs:** dogfood plan marked complete for local product shaping; PRD milestones describe shipped app Execute as ahead of the old M1 “read-only” line.

## Consequences

- Agents have one command to consume cues instead of inventing a drain sequence.
- Host uninstall no longer leaves `trace-shared` or the local plugin behind.
- App chrome labels deferred notes; SkillComposer prompts match ADR-0049.

## What would change it

Evidence that Full still leaves cues unconsumed without a host-native sessionEnd runner — then tighten the rule/hooks further without making hooks enact.
