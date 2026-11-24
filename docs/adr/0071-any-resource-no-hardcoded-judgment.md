# ADR-0071: Any resource, no hardcoded judgment

- **Status:** accepted; §6 superseded by [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Date:** 2026-11-22
- **Deciders:** Gopi
- **Related:** [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Supersedes:** the reading of ADR-0070 §4 that treated named tools (an Nx daemon, esbuild, and the same tokens) as the definition of a detached session workload; the fixed tool-cache folder list and `/tmp` name markers that decided what counted as footprint

## Context

ADR-0054 says Trace states what and why, and the harness chooses how. ADR-0070 says a session stops the workloads it owns and measures shared-cache growth and `/tmp` scratch. The first implementation of that stop and that measurement still recognized resources by name: process commands containing `nx`, `esbuild`, or `vite`, scratch files whose names contained markers such as `prettier-`, and a fixed list of tool cache directories.

That cannot work for an arbitrary resource. The next tool, port, cache, or daemon will not be on the list. The harness can already tell what a process or directory is. Trace should not keep a second, smaller opinion.

## Decision

1. **Trace works on any resource. Nothing about what the resource is is hardcoded.** The coding agent harness uses its own intelligence and, when needed, web research to figure out what a resource is and how to deal with it. It then acts the Trace way: safety boundaries, Trash plus approval for disk, stop-by-default for session-owned workloads, identity rechecks, and recording.
2. **Trace code holds only safety checks, measurements, and recordkeeping.** Judgments — what counts, what is session-owned, what to stop or keep, what a leftover is — belong to the harness, informed by provenance and memory.
3. **Session-owned workloads.** A process is session-owned when it is in the noted process tree or process group, or when all of these are true: a session-start process baseline was recorded, the process was not in it, it started on or after the session start, and its cwd is under the project. Keep preferences still apply. Pid, start time, and cwd or command are rechecked immediately before a signal. The process performing the stop is not signaled, so the report can be written.
4. **Ambiguous processes are not stopped.** A process that started during the session but has cwd outside the project, or whose cwd cannot be read, or that cannot be checked because no baseline was recorded, is reported to the agent as a candidate with that evidence. It is not signaled.
5. **Footprint is provenance and baseline, not a folder list.** `/tmp` scratch is direct children created or modified on or after session start. Cache growth is the size delta of the cache roots measured at session start. The default roots are a measurement scope: the macOS user cache root `~/Library/Caches` and the XDG cache home (`$XDG_CACHE_HOME` or `~/.cache`), included only when they exist. They are where the platform keeps caches. They are not a list of tools whose folders count. The agent reports any other paths for the session as `cache_paths` in a JSON file or on stdin to `tracectl session-start` and `tracectl session-end`. A reading that cannot be taken stays a lower bound.
6. **Historical note:** the container/simulator host-wide count probes described here were removed; they are not part of the current baseline. See [ADR-0084](0084-project-learned-resource-lifecycle.md) for the project-context, harness-led resource lifecycle.

## Consequences

- Detached daemons are owned because of when and where they started, not because of their command name.
- A process that was already running under the project at session start is not stopped unless it was noted or is in the noted tree or group.
- Agents that create caches outside the platform roots pass those paths in. Trace does not grow a tool catalog to notice them.
- Storage kind is the kind the harness records on Item / Actions. Path and name text do not select it ([ADR-0072](0072-recorded-storage-kind.md)). Project-stack strings in discovery stay display labels.
- Directory names skipped while fingerprinting (`.git`, `node_modules`, and the same) stay a measurement bound so a hash does not walk dependency trees. They are not a delete list.
- Home entry marks use a bounded nested timestamp probe so deeper writes can be compared against a starting size without recognizing a package manager or cache name. Unlinked unknown-start paths remain context; they do not create storage candidates or partial health. A measurement gap affects reliability only when evidence ties it to the session.

## What would change it

A session-owned stop that hits a process the user needed and had not marked keep, where provenance was wrong. Evidence that a platform cache root cannot be measured often enough to be a useful scope, and that the agent-reported paths are not a workable replacement. A host whose process start time cannot be compared with the session stamp.
