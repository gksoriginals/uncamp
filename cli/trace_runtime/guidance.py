"""Situation-aware project guidance access for local agent integrations."""

from __future__ import annotations

import re
import hashlib
from pathlib import Path
from typing import Any

from .memory import append_events, current_items, default_memory_dir, read_events, write_events_markdown
from .project_root import default_index_path, load_index, skills_may_act, trace_project_root
from .core import SchemaError


def _configured_project(project_path: str | Path) -> tuple[Path, dict[str, Any], Path]:
    supplied = Path(project_path).expanduser().resolve(strict=True)
    root = trace_project_root(supplied)
    if root != supplied:
        raise SchemaError("project_path must be the configured project root")
    if not skills_may_act(root):
        raise SchemaError("Trace is not configured for this project or the project is opted out")
    index = load_index(default_index_path())
    entry = next((row for row in index.get("projects", [])
                  if not row.get("opt_out") and any(
                      Path(candidate).expanduser().resolve() == root
                      for candidate in row.get("roots", [])
                  )), None)
    if entry is None:
        raise SchemaError("project is not registered in the Trace project index")
    memory_path = Path(entry.get("memory_dir") or entry.get("memory_log") or default_memory_dir(root))
    memory_path = memory_path.expanduser().resolve()
    trace_dir = (root / ".trace").resolve()
    if memory_path != trace_dir and trace_dir not in memory_path.parents:
        raise SchemaError("registered project memory path must remain inside the project's .trace directory")
    return root, entry, memory_path


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[\w./-]+", value.casefold()) if len(token) > 1}


def get_project_guidance(project_path: str | Path, query: str, limit: int = 8) -> dict[str, Any]:
    """Search registered project guidance; return candidates without choosing applicability."""
    if not isinstance(query, str) or len(query) > 2000:
        raise SchemaError("query must be text no longer than 2000 characters")
    if not 1 <= limit <= 30:
        raise SchemaError("limit must be between 1 and 30")
    root, entry, memory_path = _configured_project(project_path)
    events = read_events(memory_path)
    rows = current_items(events, project_root=root)
    terms = _tokens(query)

    candidates: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        recommendations = row.get("recommendations") or []
        searchable = " ".join([
            row.get("id", ""), row.get("name", ""), row.get("kind", ""),
            row.get("path", ""), row.get("action", ""), row.get("why", ""),
            *[" ".join(str(value) for value in [
                rec.get("situation", ""), rec.get("recommendation", ""), rec.get("scope", ""),
                *rec.get("conditions", []), *rec.get("rechecks", []),
            ]) for rec in recommendations],
        ])
        haystack = _tokens(searchable)
        score = len(terms & haystack) if terms else 1
        if score:
            candidates.append((score, {
                "id": row["id"], "name": row["name"], "kind": row["kind"],
                "location": row["path"], "event_id": row["event_id"],
                "summary": row["action"], "context": row["why"],
                "recommendations": recommendations,
                "matched_terms": sorted(terms & haystack),
            }))
    candidates.sort(key=lambda pair: (-pair[0], pair[1]["name"], pair[1]["id"]))
    return {
        "project_id": entry["id"], "project_path": str(root), "query": query,
        "results": [row for _, row in candidates[:limit]],
        "no_match": not candidates,
        "selection_note": "Results are candidates. The agent checks situation, scope, conditions, and current evidence before using any recommendation.",
    }


def record_project_guidance(
    *, project_path: str | Path, item: dict[str, Any], summary: str, context: str,
    recommendations: list[dict[str, Any]], evidence_ids: list[str], claim: str,
    can_go_when: str, agent: str, session_id: str, decision_reasoning: str,
    base_event_id: str | None = None,
) -> dict[str, Any]:
    """Append new project guidance or a compare-and-swap revision of its current head."""
    root, entry, memory_path = _configured_project(project_path)
    if not isinstance(item, dict):
        raise SchemaError("item must include id, name, kind, and location")
    item_id = item.get("id")
    if not isinstance(item_id, str) or not item_id.strip():
        raise SchemaError("item.id must be a non-empty stable resource identity")
    current = next((row for row in current_items(read_events(memory_path), project_root=root)
                    if row.get("id") == item_id), None)
    if current and base_event_id != current["event_id"]:
        raise SchemaError("guidance changed since it was read; retrieve the latest item and reconcile before recording")
    if not current and base_event_id is not None:
        raise SchemaError("base_event_id does not identify a current item")
    if current and (item.get("location") != current["path"]):
        raise SchemaError("an item's location cannot change through guidance update; record and review identity explicitly")

    from datetime import datetime, timezone
    from uuid import uuid4

    event = {
        "schema_version": 1,
        "event_id": f"guidance-{uuid4().hex}",
        "event_type": "item_instruction",
        "what": {
            "id": item_id, "name": item.get("name"), "kind": item.get("kind"),
            "location": item.get("location"),
        },
        "action": summary,
        "why": context,
        "recommendations": recommendations,
        "claim": claim,
        "agent": {"harness": agent, "session_id": session_id},
        "project": {"id": entry["id"], "consumers": entry.get("agents", [])},
        "created": {"at": datetime.now(timezone.utc).isoformat(),
                    "source": {"observed": "observed", "inferred": "inferred", "verified": "discovered"}[claim]},
        "can_go_when": can_go_when,
        "evidence_ids": evidence_ids,
        "correction_of": base_event_id,
        "decision_reasoning": decision_reasoning,
    }
    if memory_path.suffix == ".jsonl":
        written = append_events(memory_path, [event])
    else:
        written = write_events_markdown(memory_path, [event])
    return {"ok": True, "project_id": entry["id"], "item_id": item_id, "event_id": written[0]["event_id"],
            "revision_of": base_event_id}


def record_project_outcome(
    *, project_path: str | Path, item: dict[str, Any], summary: str, context: str,
    cleanup: dict[str, Any], evidence_ids: list[str], can_go_when: str,
    agent: str, session_id: str,
) -> dict[str, Any]:
    """Append a verified outcome receipt. This records an action already completed elsewhere."""
    root, entry, memory_path = _configured_project(project_path)
    if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
        raise SchemaError("item must include a stable id, name, kind, and location")
    operation_id = cleanup.get("operation_id") if isinstance(cleanup, dict) else None
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise SchemaError("cleanup.operation_id is required for an outcome receipt")
    event_id = "mcp-outcome-" + hashlib.sha256(
        f"{entry['id']}\0{item['id']}\0{operation_id}".encode("utf-8")
    ).hexdigest()[:24]
    previous = next((event for event in read_events(memory_path) if event.get("event_id") == event_id), None)
    if previous:
        if previous.get("event_type") == "cleanup_outcome" \
                and (previous.get("what") or {}).get("id") == item["id"] \
                and previous.get("cleanup") == cleanup:
            return {"ok": True, "already_recorded": True, "project_id": entry["id"],
                    "item_id": item["id"], "event_id": event_id}
        raise SchemaError("operation_id already belongs to a different outcome receipt")

    from datetime import datetime, timezone

    what = {key: item[key] for key in ("id", "name", "kind", "location", "bytes") if key in item}
    if item.get("runtime_identity") is not None:
        what["runtime_identity"] = item["runtime_identity"]
    event = {
        "schema_version": 1, "event_id": event_id, "event_type": "cleanup_outcome",
        "what": what, "action": summary, "why": context, "cleanup": cleanup,
        "claim": "verified", "agent": {"harness": agent, "session_id": session_id},
        "project": {"id": entry["id"], "consumers": entry.get("agents", [])},
        "created": {"at": datetime.now(timezone.utc).isoformat(), "source": "observed"},
        "can_go_when": can_go_when, "evidence_ids": evidence_ids, "correction_of": None,
    }
    if memory_path.suffix == ".jsonl":
        written = append_events(memory_path, [event])
    else:
        written = write_events_markdown(memory_path, [event])
    return {"ok": True, "already_recorded": False, "project_id": entry["id"],
            "item_id": item["id"], "event_id": written[0]["event_id"]}
