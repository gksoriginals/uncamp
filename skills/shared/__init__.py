"""Shared Trace skill helpers."""

from .index import default_index_path, upsert_project
from .memory import append_events, default_memory_dir, default_memory_log, validate_event, write_events_markdown
from .queue import default_queue_path, upsert_items, write_queue
from .redact import redact_text
from .categories import (
    ensure_seed,
    kind_location,
    load_categories,
    suggest_kind,
    upsert_category,
)
from .project_mode import allows_cleanup, read_mode, write_mode
from .preferences import load_preferences, write_preferences
from .safety import fingerprint, fingerprint_matches, is_never_delete, is_trace_state
from .suppressions import is_suppressed, load_suppressions, suppress, unsuppress
from .trash import TrashError, move_to_trash
from .project_scope import skills_may_act
from .worktrees import assess_all, assess_worktree, remove_worktree

__all__ = [
    "TrashError",
    "allows_cleanup",
    "append_events",
    "assess_all",
    "assess_worktree",
    "default_index_path",
    "default_memory_dir",
    "default_memory_log",
    "default_queue_path",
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
    "redact_text",
    "remove_worktree",
    "skills_may_act",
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
