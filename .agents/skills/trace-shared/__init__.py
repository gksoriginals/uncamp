"""Shared Trace skill helpers."""

from .index import default_index_path, upsert_project
from .memory import append_events, default_memory_dir, default_memory_log, validate_event, write_events_markdown
from .queue import default_queue_path, upsert_items, write_queue
from .redact import redact_text
from .categories import (
    ensure_seed,
    kind_location,
    load_categories,
    recorded_kind,
    suggest_kind,
    upsert_category,
)
from .project_mode import allows_cleanup, read_mode, write_mode
from .preferences import load_preferences, write_preferences
from .safety import fingerprint, fingerprint_matches, is_never_delete, is_trace_state
from .suppressions import is_suppressed, load_suppressions, suppress, unsuppress
from .trash import TrashError, move_to_trash
from .project_scope import skills_may_act
from .project_root import trace_project_root
from .hook_queue import drain_hooks

__all__ = [
    "TrashError",
    "allows_cleanup",
    "append_events",
    "default_index_path",
    "default_memory_dir",
    "default_memory_log",
    "default_queue_path",
    "drain_hooks",
    "ensure_seed",
    "fingerprint",
    "fingerprint_matches",
    "is_never_delete",
    "is_suppressed",
    "is_trace_state",
    "kind_location",
    "load_categories",
    "load_preferences",
    "load_suppressions",
    "move_to_trash",
    "read_mode",
    "recorded_kind",
    "redact_text",
    "skills_may_act",
    "trace_project_root",
    "suggest_kind",
    "suppress",
    "unsuppress",
    "upsert_category",
    "upsert_items",
    "upsert_project",
    "validate_event",
    "write_events_markdown",
    "write_mode",
    "write_preferences",
    "write_queue",
]
