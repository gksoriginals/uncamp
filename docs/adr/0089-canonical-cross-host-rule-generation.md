# ADR-0089: Generate host instructions from one policy source

- **Status:** accepted
- **Date:** 2026-11-26
- **Deciders:** Gopi
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0074](0074-one-hook-source-and-consolidated-shared-modules.md), [ADR-0079](0079-canonical-source-layout.md), [ADR-0088](0088-user-directed-baseline-resource-scope.md)

## Context

Trace's project rule was authored in `agent-rules/project-rule.md`, but host plugin rule files and checked-in project markers could be edited independently. The separate copies had drifted, leaving Claude with guidance that contradicted the current policy. Existing plugin synchronization copied those files but did not establish that their policy content came from the canonical source.

## Decision

1. `agent-rules/project-rule.md` is the single host-neutral source for always-on Trace policy.
2. `scripts/sync_rules.py` generates host rule wrappers and reconciles the Trace-managed blocks in tracked project instruction files. It preserves surrounding project content and collapses duplicate Trace-managed blocks.
3. Project and global Claude/Codex installation code continues to embed the packaged canonical policy. Cursor and Antigravity plugin rule files are generated from that same policy with only host-specific metadata around it.
4. CI runs `scripts/sync_rules.py --check` before generation. A stale or duplicated generated surface fails the check. Plugin synchronization then packages and checks generated host and repository mirrors.
5. Handwritten content outside Trace-managed markers remains owned by its host project. Global user instruction files are updated only through the normal Trace installer.
6. Host management commands such as `tracectl init` do not route through a project-local CLI shim. This keeps global installs on the selected source or installed runtime instead of an older project copy.

## Consequences

- Policy edits start in `agent-rules/project-rule.md`, followed by `python3 scripts/sync_rules.py` and `python3 scripts/sync_plugins.py`.
- The alignment tests cover project installer output, global Claude/Codex rule generation in an isolated home, plugin sources, packaged copies, and host installation from a project that has a local CLI shim.
- CI catches checked-in source and mirror drift. It cannot observe arbitrary user-home files on CI machines; the Trace installer writes those from the packaged canonical policy, and isolated installation tests verify that path.
