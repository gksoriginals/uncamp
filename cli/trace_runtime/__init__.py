"""Shared Trace skill helpers."""

from .project_root import default_index_path, skills_may_act, trace_project_root, upsert_project
from .memory import append_events, default_memory_dir, default_memory_log, validate_event, write_events_markdown
from .hook_queue import default_queue_path, drain_hooks, upsert_items, write_queue
from .core import redact_text
from .preferences import (
    allows_cleanup,
    is_suppressed,
    load_preferences,
    load_suppressions,
    read_mode,
    suppress,
    unsuppress,
    write_mode,
    write_preferences,
)
from .trash import (
    TrashError,
    fingerprint,
    fingerprint_matches,
    is_never_delete,
    is_trace_state,
    move_to_trash,
)

__all__ = [
    "TrashError",
    "allows_cleanup",
    "append_events",
    "default_index_path",
    "default_memory_dir",
    "default_memory_log",
    "default_queue_path",
    "drain_hooks",
    "fingerprint",
    "fingerprint_matches",
    "is_never_delete",
    "is_suppressed",
    "is_trace_state",
    "load_preferences",
    "load_suppressions",
    "move_to_trash",
    "read_mode",
    "redact_text",
    "skills_may_act",
    "trace_project_root",
    "suppress",
    "unsuppress",
    "upsert_items",
    "upsert_project",
    "validate_event",
    "write_events_markdown",
    "write_mode",
    "write_preferences",
    "write_queue",
]
