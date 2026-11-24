# ADR-0040: Kind-scoped item memory and Home coalescing

- **Status:** accepted; shared policy scope superseded by [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0039](0039-project-discovery-vs-full-mode.md)

## Context (historical)

Flat per-path Item / Actions rows duplicated shared policy (e.g. Cursor and Codex skill installs with the same action). Users want one memory per resource **kind** when policy is shared, updated as the situation changes, and separate memories (or body cases) only when policy diverges.

## Decision (historical; follow ADR-0084 for current behavior)

1. Prefer a **kind-scoped** `item_instruction` with `what.location = category:<kind>` and `what.kind = <kind>`. Registry at `.trace/categories.json` (seeded kinds + allowlisted SF Symbols); agents may add kinds.
2. Path-scoped instructions are **exceptions** (or legacy). Home omits path rows that share the same normalized action as the kind-scoped policy. Without a kind-scoped row, Home **coalesces** path rows with the same kind + action into one display row; divergent actions split.
3. Coalescing/kind rows are presentation and shared policy — **not** cleanup authorization. Trash still requires Full mode, consent, and exact-path fingerprint checks on concrete targets discovered at action time.
4. Project Discovery|Full mode is re-read from `.trace/project-mode.json` on every refresh, including automatic refresh (must not drop `mode` when the index omits it).

## Consequences

- Skills write/update kind memories for shared policy; invent path exceptions only when needed.
- Existing per-path memories still appear (coalesced) until migrated to kind-scoped rows.
- Does not restore ADR-0027 category-as-permission.
