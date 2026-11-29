# ADR-0066: Stable resource and runtime identities

- **Status:** accepted; resource guidance is now defined by [ADR-0094](0094-situation-based-shared-project-guidance.md).
- **Current guidance contract:** each item uses its stable `what.id`, readable name, descriptive kind, and exact location. Multiple situations for that resource live in its `recommendations` array.
- **Runtime identity:** runtime locations use `runtime://<kind>/<id>` with a matching structured `what.runtime_identity`. Process receipts include PID, start time, and absolute executable path; do not store command arguments or secrets. Runtime targets never enter filesystem Trash APIs.
- **Source of truth:** [item-memory.md](../../cli/trace_runtime/item-memory.md).

Earlier setup-cue and row-grouping details in this stable ADR path no longer define the current agent or app interfaces.
