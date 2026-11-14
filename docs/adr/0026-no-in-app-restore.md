# ADR-0026: No in-app Restore action

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi

## Context

The Activity UI exposed a Restore button for journaled items moved to macOS Trash. The owner decided that a separate Restore control in Trace has no value.

## Decision

Remove the Restore button, confirmation dialog, and handler from the app UI. Trace continues to move eligible items to macOS Trash after explicit consent. Users manage recovery through macOS Trash.

## Consequences

Activity history can still report restored journal entries produced by legacy app versions, but Trace no longer offers in-app restoration. Existing journal fields and database compatibility remain available for reading historical records.

## What would change it

The owner requests a specific recovery flow that offers a clear benefit beyond macOS Trash.
