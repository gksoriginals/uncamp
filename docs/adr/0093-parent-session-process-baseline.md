# ADR-0093 Parent session process baseline

> **Agent interface update:** The child-project cue now directs agents to Trace MCP, as specified in [ADR-0094](0094-situation-based-shared-project-guidance.md), instead of `tracectl brief`.

- **Status:** accepted
- **Date:** 2026-11-26
- **Related:** [ADR-0073](0073-hook-owned-session-lifecycle.md), [ADR-0088](0088-user-directed-baseline-resource-scope.md)

## Context

Claude may start in a workspace folder above several configured repositories. Trace discovers the actual project later, after tasks could already have started processes.

## Decision

When a host provides an exact session ID and SessionStart runs above an indexed, eligible project, capture process identities and the host anchor in local Trace state. The start cue directs the agent to use Trace MCP in the child project. The first eligible child to open that session claims it. Stop and SessionEnd from the original parent route to that child. Independent projects and concurrent sessions have separate boundaries.

If a resumed host presents the same session ID after its prior project record has closed, a late project open reopens the record when an unclaimed parent baseline exists for that project, or when the host process identity differs from the closed record. The first case claims the parent baseline; the second records a new late-open window because no trustworthy parent baseline is available. An unchanged host with no unclaimed parent baseline does not reopen the closed record. A claimed deferred record is never reused as a new baseline.

The pending record expires after one day. Trace removes it on successful session close or prunes it during a later capture. It stores process IDs and start times, with the anchor used for ownership checks. Trace creates no project state in the parent and takes no parent storage measurements. It starts project storage measurement at attachment time and labels overall health partial. Existing consent and process ownership checks still apply.

## Alternatives

Starting in the child gives Trace full baseline coverage. Choosing a child at startup could attribute work to the wrong repository. Taking storage measurements across all children would read unrelated projects and add startup work.

## Verification

Test real hooks and CLI entry points with two eligible children and a process started between SessionStart and attachment. Verify that only the claimant inherits the original process baseline and that closing from the parent records partial health in the claimant. Also resume from a parent folder after a closed record and verify that the unclaimed baseline is attached and the old window is retained in history.
