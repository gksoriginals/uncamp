# ADR-0041: Suppress an exact resource from Trace

- **Status:** accepted; current suppression scope is an exact resource identity or explicit parent path.
- **Storage:** project preferences in `.trace/preferences.json`.
- **Current guidance schema:** [item-memory.md](../item-memory.md).

The app may hide an exact resource row from current attention. It does not remove project history. A suppression is advisory to Trace workflows and does not authorize or execute a native resource action. Parent-path suppression applies only when that path is explicitly saved; no kind or category lookup is involved.
