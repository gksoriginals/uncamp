"""Exact-item standing consent (ADR-0002 / ADR-0053).

Kind-scoped Item / Actions is policy (how), not Trash consent.
Skip asking again only when an approval names the same absolute path
and the same fingerprint. Kind-wide wording never grants a new path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .safety import fingerprint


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
