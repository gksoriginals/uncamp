"""Exact-item consent and approvals recorded in project memory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .memory import current_items, default_memory_dir, default_memory_log, read_events
from .trash import fingerprint


# Exact-item standing consent (ADR-0002 / ADR-0053).

def normalize_approval(entry: dict[str, Any] | str) -> dict[str, str] | None:
    """Accept {path, fingerprint} or legacy 'path' strings (no standing skip)."""
    if isinstance(entry, str):
        # Path-only strings are this-turn consent, not standing permission.
        return None
    if not isinstance(entry, dict):
        return None
    path = entry.get("path") or entry.get("location")
    fp = entry.get("fingerprint") or entry.get("expected_fingerprint")
    if not isinstance(path, str) or not path.strip():
        return None
    if not isinstance(fp, str) or not fp.strip():
        return None
    return {"path": str(Path(path).expanduser()), "fingerprint": fp.strip()}


def standing_approvals(entries: list[Any] | None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for entry in entries or []:
        normalized = normalize_approval(entry)
        if normalized is not None:
            out.append(normalized)
    return out


def paths_match(left: Path | str, right: Path | str) -> bool:
    try:
        a = Path(left).expanduser().resolve()
        b = Path(right).expanduser().resolve()
    except OSError:
        return str(Path(left).expanduser()) == str(Path(right).expanduser())
    return a == b


def exact_item_approved(
    path: Path | str,
    *,
    expected_fingerprint: str | None = None,
    approvals: list[Any] | None = None,
) -> bool:
    """True only for an exact path + fingerprint pair already approved."""
    target = Path(path).expanduser()
    fp = expected_fingerprint
    if fp is None and target.exists():
        fp = fingerprint(target)
    if not fp or fp == "missing":
        return False
    for approval in standing_approvals(approvals):
        if paths_match(approval["path"], target) and approval["fingerprint"] == fp:
            return True
    return False


def require_exact_or_ask(
    path: Path | str,
    *,
    expected_fingerprint: str | None = None,
    approvals: list[Any] | None = None,
    this_turn_consent: bool = False,
) -> dict[str, Any]:
    """Decide whether Trash may proceed without a fresh harness ask.

    this_turn_consent=True means the user just said yes for this path in-session
    (still requires fingerprint recheck at the boundary).
    """
    target = Path(path).expanduser()
    fp = expected_fingerprint or (fingerprint(target) if target.exists() else "missing")
    if this_turn_consent:
        return {"may_skip_ask": True, "reason": "this-turn-consent", "fingerprint": fp}
    if exact_item_approved(target, expected_fingerprint=fp, approvals=approvals):
        return {"may_skip_ask": True, "reason": "exact-item-standing", "fingerprint": fp}
    return {
        "may_skip_ask": False,
        "reason": "ask-required",
        "fingerprint": fp,
        "note": "Kind-scoped instructions are not standing Trash consent for new paths.",
    }


# Standing exact-path approvals on current item_instruction revisions (ADR-0059).

def approvals_from_event(event: dict[str, Any] | None) -> list[dict[str, str]]:
    if not isinstance(event, dict):
        return []
    raw = event.get("approvals")
    if raw is None and isinstance(event.get("what"), dict):
        raw = event["what"].get("approvals")
    return standing_approvals(raw if isinstance(raw, list) else [])


def _memory_source(root: Path) -> Path | None:
    mem = default_memory_dir(root)
    if mem.exists():
        return mem
    log = default_memory_log(root)
    return log if log.exists() else None


def load_project_approvals(project_root: Path | str) -> list[dict[str, str]]:
    """Union of standing approvals from *current* item_instruction revisions only.

    Superseded revisions (correction_of chains / replaced same-path heads) must
    not keep a revoked exact approval alive for consent_check.
    """
    root = Path(project_root).expanduser().resolve()
    source = _memory_source(root)
    if source is None:
        return []
    events = read_events(source)
    by_id = {e.get("event_id"): e for e in events if e.get("event_id")}
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for row in current_items(events, project_root=root):
        event = by_id.get(row.get("event_id"))
        for approval in approvals_from_event(event):
            key = (approval["path"], approval["fingerprint"])
            if key in seen:
                continue
            seen.add(key)
            out.append(approval)
    return out


def validate_approvals_field(value: Any) -> list[dict[str, Any]]:
    """Normalize optional item_instruction.approvals for schema/recorder."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("approvals must be a list")
    out: list[dict[str, Any]] = []
    for entry in value:
        normalized = normalize_approval(entry)
        if normalized is None:
            continue
        row = dict(normalized)
        if isinstance(entry, dict):
            for key in ("scope", "granted_at", "source"):
                if entry.get(key) not in (None, ""):
                    row[key] = entry[key]
        out.append(row)
    return out
