# ADR-0029: Resource behavior changes trigger memory updates

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi

## Context

Home uses project memory as the ground truth for Trace's behavior by resource type. A resource may be kept, reused, replaced, moved, removed, or handled differently as project conditions change. A hook queue entry alone does not investigate or record those changes, and stale memory can leave Home showing an obsolete action.

## Decision

Whenever evidence or user feedback indicates Trace's behavior for a resource type changed, the coding harness investigates current evidence and updates or corrects project memory before ending that work session. The trigger is general to resource types and behavior changes; it is not tied to builds, a particular installer, or another specific resource. Stop/session-end hooks remain lightweight change hints only. They never perform the investigation or memory write.

## Consequences

The trace-memory-writer skill and project rules name behavior changes as an explicit trigger. The writer records current evidence and conditions, preserves old events append-only, and marks the current behavior with a correction/replacement event. The app reads the resulting project memory as ground truth. This updates the memory contract without making memory an action authority; current user intent and safety rules continue to apply.

## What would change it

Evidence that behavior changes are reliably recorded through another mechanism with equivalent accuracy and append-only provenance.
