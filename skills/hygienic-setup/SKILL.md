---
name: trace-hygienic-setup
description: Use without being asked before npm install, pnpm install, pip install, a python venv, a container image, model weights, a dataset copy, or rebuilding outputs. Consult memory, reuse existing resources and ask about redundant or superseded items; new installs and removals need consent.
---

# Trace — hygienic setup

Prevent avoidable storage before it lands.

## When to use

- Before `npm`/`pnpm`/`pip`/venv/toolchain installs
- Before containers, model weights, or dataset materialization
- Before rebuilding project outputs
- When a shared store already holds what you need

## Steps

1. Consult project memory and inspect relevant existing resources before storage-producing work: builds, containers, caches, environments, models and data. Identify reusable, redundant or superseded items and their consumers. Keep project-specific paths, tool choices and lifecycle decisions in memory, not in this skill.
2. Ask what to do with exact redundant or superseded items, unless those items already have explicit consent. Inspection is read-only; do not silently remove anything. For work already necessary to the requested task, do not ask a redundant question merely to create its normal outputs. Prefer an existing suitable location or resource over another copy; explain when a separate copy is needed.
3. Ask before a new install, environment, container, model or dataset materialization, unless that exact setup was already approved. Task approval does not authorize deleting old builds.
4. Look up the current healthy practice for that tool version; add steps to this agent's own checklist.
5. Prefer project-local installs when appropriate. If a shared store already has the dependency, **record that store and do not copy** it into the project.
6. Never install under protected trees (Mail, Photos, system paths). Queue Decide-later instead.
7. Record the decision and change with the memory writer: what, why, where, how to recreate/reverse, which project depends on it.
8. Next time, follow a recorded decision for that exact item. For actual cleanup or a completed review with nothing to clean, read `../trace-shared/cleanup-records.md` in an installed host, or `../shared/cleanup-records.md` in the source repository.

## Safety

- Explicit consent is required before removals and new installations unless the exact item/setup was already approved. Read-only inspection and necessary task outputs do not need another ask.
- Shared ≠ automatically delete or copy.
- Original datasets stay sources of truth.

## Keep routine work light

Reuse the last relevant memory and inspect only storage affected by the current task or changed evidence. Do not repeat a full project sweep, research unchanged tool setup, or start another agent just because a turn ended. A broader catch-up pass belongs to an explicit deeper review or a concrete coverage gap. This is scope control, not a token or time cap.
