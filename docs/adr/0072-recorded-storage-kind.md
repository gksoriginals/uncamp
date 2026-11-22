# ADR-0072: Storage kind is recorded, not inferred

- **Status:** accepted
- **Date:** 2026-11-22
- **Deciders:** Gopi
- **Related:** [ADR-0047](0047-unknown-kind-research-and-lock.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0071](0071-any-resource-no-hardcoded-judgment.md)
- **Supersedes:** the ADR-0071 consequence that left `suggest_kind` and `CategoryRegistry.suggestKind` as a later decision

## Context

ADR-0071 removed tool-name ownership and fixed cache-folder footprint. Kind labels were left in place because storage tests pinned them and they did not choose a stop or a byte delta. They still decided a kind from path and name text: a directory containing `DerivedData` became `builds`, and a kind suppression could match that guess. The next resource is not on that list. Gopi approved removing storage-side hardcoding on 22 November 2026.

## Decision

1. **The harness records the kind.** After it researches what a resource is, it writes `what.kind` on Item / Actions (and `categories.json` when the id is new). Trace does not map path text, file names, or extensions to a kind.
2. **Unrecorded kind stays `other`.** That value groups a row for display. It does not mean the path was recognized, and it does not authorize Trash, stop, or keep.
3. **Kind suppression matches a recorded kind or a `category:` location.** A path alone does not inherit a suppressed kind.
4. **Safety boundaries stay fixed.** Never-touch, Trash-only, fingerprint recheck, and identity recheck are unchanged. Fingerprint skip names that only bound hashing cost stay a measurement limit.

## Consequences

- `suggest_kind` ignores name and path. Callers use the recorded kind.
- Home can show `other` until the harness records a kind. Coalescing still groups rows that share a recorded kind and the same action.
- Project-stack strings in discovery stay display labels. They do not assign a storage kind.

## What would change it

Evidence that an unrecorded `other` row caused a Trash or a stop the user did not approve. Evidence that kind-scoped memory cannot be written without a path guess.
