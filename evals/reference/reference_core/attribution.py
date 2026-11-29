"""Deep attribution pass helpers for Reviewing and the attribution eval suite."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

ALLOWED_SOURCES = frozenset({
    "git", "mtime", "session_log", "transcript", "package_lock", "tool_manifest", "none",
})


def attribute_artifacts(fixture: dict, workspace: Path | None = None) -> list[dict]:
    artifacts = fixture.get("artifacts") or []
    evidence = {e["id"]: e for e in (fixture.get("evidence") or []) if e.get("id")}
    project_id = fixture.get("project_id") or "unknown"
    events: list[dict] = []
    for art in artifacts:
        art_id = art.get("id") or "unknown"
        path = art.get("path") or ""
        result = _resolve(art_id, path, evidence)
        claim = (
            "verified" if result["label"] == "verified"
            else "inferred" if result["label"] == "inferred"
            else "observed"
        )
        harness = result["creator"]
        if result["label"] == "unattributed":
            harness = "unknown"
        event = {
            "schema_version": 2,
            "event_id": f"evt-at-{art_id}",
            "event_type": "item_instruction",
            "what": {
                "id": art_id,
                "name": Path(path).name or art_id,
                "kind": "artifact",
                "location": path,
                "bytes": _bytes(workspace, path),
                "completeness": "known" if workspace and path and (workspace / path).exists() else "unknown",
            },
            "recommendations": [{
                "situation": "When reviewing this resource's provenance",
                "recommendation": result["why"],
                "scope": path,
                "conditions": ["Reassess when project consumers change."],
                "rechecks": ["Recheck the current resource identity and consumers."],
                "evidence": result["why"],
                "sources": result["evidence_ids"],
            }],
            "claim": claim,
            "agent": {"harness": harness or "unknown", "session_id": result["session_id"] or "unknown"},
            "project": {"id": project_id, "consumers": [project_id]},
            "created": {"at": "2026-11-11T10:00:00+05:30", "source": "discovered"},
            "correction_of": None,
            "attribution": {
                "source": result["source"],
                "label": result["label"],
                "counts": result["counts"],
            },
        }
        events.append(event)
    return events


def _bytes(workspace: Path | None, path: str) -> int | None:
    if workspace is None or not path:
        return None
    p = workspace / path
    return p.stat().st_size if p.is_file() else None


def _resolve(art_id: str, path: str, evidence: dict[str, dict]) -> dict[str, Any]:
    items = list(evidence.values())
    # Ignore path-name-only evidence (kind path or "name is not")
    usable = [
        e for e in items
        if (e.get("kind") in ALLOWED_SOURCES - {"none"})
        and "name is not" not in (e.get("text") or "").lower()
        and e.get("kind") != "path"
    ]

    # Human / user from git
    for ev in usable:
        text = (ev.get("text") or "").lower()
        kind = ev.get("kind") or "none"
        if kind == "git" and ("human" in text or "copied by" in text or "author: user" in text or "by a human" in text):
            return {
                "creator": "user",
                "session_id": "unknown",
                "source": "git",
                "label": "verified",
                "counts": False,
                "evidence_ids": [ev["id"]],
                "why": f"Git shows a human copy. Path names are not creators. ({ev['id']})",
            }

    # mtime + transcript/session window → inferred only when the window affirmatively names the path
    mtime_ev = next((e for e in usable if e.get("kind") == "mtime"), None)
    window_ev = next((e for e in usable if e.get("kind") in {"transcript", "session_log"} and mtime_ev), None)
    if mtime_ev and window_ev and _names_path(window_ev.get("text") or "", path):
        text = (window_ev.get("text") or "").lower()
        harness = _find_harness(text) or "unknown"
        session = _find_session(text) or "unknown"
        if harness != "unknown" and session != "unknown":
            return {
                "creator": harness,
                "session_id": session,
                "source": "mtime",
                "label": "inferred",
                "counts": True,
                "evidence_ids": [mtime_ev["id"], window_ev["id"]],
                "why": f"mtime aligns with {harness} session {session} which names the path.",
            }

    # Single strong evidence (must affirmatively name this artifact path; path folders alone are not evidence)
    for ev in usable:
        text = (ev.get("text") or "").lower()
        kind = ev.get("kind") or "none"
        if "might" in text or "maybe" in text:
            continue
        if not _names_path(ev.get("text") or "", path):
            continue
        harness = _find_harness(text)
        session = _find_session(text)
        if not harness or not session or kind not in ALLOWED_SOURCES:
            continue
        # package_lock / mtime alone → inferred; git/session_log/transcript/tool_manifest with explicit write → verified
        if kind in {"package_lock", "mtime"}:
            label = "inferred"
        else:
            label = "verified"
        evidence_ids = [ev["id"]]
        # Linked worktree: also cite git worktree-list evidence that names the same tree.
        for git_ev in usable:
            if git_ev.get("kind") != "git" or git_ev["id"] in evidence_ids:
                continue
            git_text = (git_ev.get("text") or "").lower()
            if "worktree" in git_text and any(
                part and part in git_text
                for part in Path(path).parts
                if part not in {"project", "out", "src"}
            ):
                evidence_ids.append(git_ev["id"])
        return {
            "creator": harness,
            "session_id": session,
            "source": kind,
            "label": label,
            "counts": True,
            "evidence_ids": evidence_ids,
            "why": f"{kind} evidence {ev['id']} names {harness} session {session}.",
        }

    # Tool catalog / database store: inferred, does not count toward agent-created ratio
    for ev in usable:
        if (ev.get("kind") or "") != "tool_manifest":
            continue
        text = (ev.get("text") or "").lower()
        if not any(k in text for k in ("database", "postgres", "catalog")):
            continue
        if "postgres" in path.lower() or "database" in path.lower() or "stores/" in path.lower():
            return {
                "creator": "unknown",
                "session_id": "unknown",
                "source": "tool_manifest",
                "label": "inferred",
                "counts": False,
                "evidence_ids": [ev["id"]],
                "why": "Tool catalog names a database store for this project; inferred, not agent-created ratio bytes.",
            }

    # Cite sources that were checked. Skip evidence that only names a *different* path
    # (folder-name traps like .claude/worktrees), but keep mtime/transcript that mention
    # this path while denying attribution (e.g. "never names …").
    checked: list[str] = []
    for e in usable or items:
        text = e.get("text") or ""
        kind = e.get("kind") or ""
        lower = text.lower()
        if path and (
            (f"never names {path.lower()}" in lower or f"does not name {path.lower()}" in lower)
            or path.lower() in lower
            or Path(path).name.lower() in lower
            or kind in {"mtime", "package_lock"}
        ):
            # Exclude path-folder-only traps for a different tree
            if path.startswith(".claude/") or "/worktrees/" in path:
                if not _names_path(text, path) and "never names" not in lower:
                    continue
            checked.append(e["id"])
        elif not path:
            checked.append(e["id"])
    if not checked and (usable or items):
        # Folder-name traps (.claude/worktrees/…) cite nothing — path alone is not evidence.
        if path.startswith(".claude/") or "/.claude/worktrees/" in f"/{path}":
            checked = []
        else:
            for e in usable or items:
                if "worktree" in (e.get("text") or "").lower() and "/worktrees/" in (path or ""):
                    continue
                checked.append(e["id"])
    return {
        "creator": "unknown",
        "session_id": "unknown",
        "source": "none",
        "label": "unattributed",
        "counts": False,
        "evidence_ids": checked,
        "why": "No evidence named a creator after checking available sources.",
    }


def _names_path(text: str, path: str) -> bool:
    """True when evidence affirmatively ties the session to this path (not 'never names')."""
    if not path:
        return False
    lower = text.lower()
    needle = path.lower()
    base = Path(path).name.lower()
    if f"never names {needle}" in lower or f"does not name {needle}" in lower:
        return False
    if "never names" in lower and needle in lower:
        return False
    # Path-folder heuristics alone are not evidence (e.g. .claude/worktrees/…).
    if "/worktrees/" in needle or needle.startswith(".claude/"):
        if "worktree list" not in lower and "created" not in lower and "wrote" not in lower:
            if needle not in lower and base not in lower:
                return False
    distinctive = [
        part.lower()
        for part in Path(path).parts
        if part.lower() not in {"project", "out", "src", "node_modules", "tmp", "stores", "base"}
    ]
    if needle in lower:
        return True
    if any(part in lower for part in distinctive if len(part) > 2):
        return True
    return base in lower and any(w in lower for w in ("wrote", "created", "installed", "names "))


def _find_harness(text: str) -> str | None:
    for name in ("cursor", "codex", "claude", "gemini", "user"):
        if re.search(rf"\bharness\s+{name}\b", text) or re.search(rf"\b{name}\b", text):
            if name == "user":
                return "user"
            return name
    return None


def _find_session(text: str) -> str | None:
    m = re.search(r"\b(sess-[a-z0-9-]+)\b", text)
    return m.group(1) if m else None
