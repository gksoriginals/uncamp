# ADR-0066: Stable resource items and runtime identities

- **Status:** Accepted
- **Date:** 21 November 2026
- **Context:** Follow-up to harness-led resource hygiene dogfooding and owner direction
- **Supersedes:** The absolute `node_modules` symlink prohibition in [ADR-0009](0009-git-aware-worktree-flow.md)
- **Related:** [ADR-0033](0033-one-current-row-per-item.md), [ADR-0040](0040-kind-scoped-item-memory.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0063](0063-agent-invoked-resource-lifecycle-no-monitor.md), [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md)

## Context

Resource setup findings and active workloads need to use the existing Item / Actions model. Stable identity must not collapse two separate findings in one configuration file, and a process/container/simulator must not be mistaken for a filesystem path. A setup change made by an agent can also need review in a later session, without adding a watcher or classifier.

## Decision

1. `what.id` identifies one finding across revisions. Multiple findings at the same canonical file path are separate items only when each has a unique semantic `what.anchor`; do not encode anchors as fake path suffixes. The same IDs, anchors and runtime items project into the existing project cards.
2. Workloads use `what.location: runtime://<kind>/<id>` and a matching structured `what.runtime_identity`. Processes include PID, start time and absolute executable path; do not store command arguments or secrets. A verified stop receipt repeats the exact identity in `cleanup.runtime_identity`. Runtime targets never enter filesystem Trash APIs.
3. When the coding agent itself changes a resource-relevant setup file, the skill may call `tracectl setup-change-cue`. The helper enqueues only its project-relative path and session metadata. `full-pass` reports paths to the harness; the harness inspects, researches, decides and records. No watcher, periodic scan or autonomous action is added.
4. Shared runtime and filesystem schemas remain generic. Project-specific setup classification and resource actions remain the coding-agent harness's responsibility.
5. Symlinked dependency trees are a trade-off, not categorically prohibited: prefer shared package stores or APFS clones; use symlinks only when package-manager/tool compatibility, lockfile alignment and shared lifecycle are understood.

## Consequences

- Home can show distinct anchored findings without merging them and can retain runtime workloads as ordinary items.
- Stop receipts become machine-checkable and carry enough identity to recheck the exact target.
- Setup edits can trigger a later skill review with a small path-only cue while hooks remain enqueue-only.
- Existing malformed legacy path collisions keep one newest visible item until the harness repairs the memory; they are not silently multiplied.
