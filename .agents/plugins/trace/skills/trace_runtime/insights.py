"""Compose the Insights surface from existing session and memory records.

The design needs KPIs, a baseline ring, per-agent session/trash totals, and
recent session outcomes. Those values are derived from session receipts,
cleanup_outcome memory events with known trash bytes, and the trash ledger.
No new sensors are required; this module only composes what was already stored.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONDITION_ORDER = ("cpu_percent", "memory_bytes", "disk_bytes", "processes")
CONDITION_LABELS = {
    "cpu_percent": "CPU",
    "memory_bytes": "Mem",
    "disk_bytes": "Disk",
    "processes": "Proc",
}


def normalize_host(value: str | None) -> str:
    raw = (value or "unknown").strip().lower().replace("_", "-").replace(" ", "-")
    if raw in {"claude", "claude-code", "anthropic"}:
        return "claude"
    if raw in {"codex", "codex-cli", "openai"}:
        return "codex"
    if raw in {"cursor", "cursor-agent"}:
        return "cursor"
    if raw in {"antigravity", "agy", "gemini"}:
        return "antigravity"
    if raw in {"windsurf", "devin"}:
        return "windsurf"
    if raw in {"copilot", "github-copilot"}:
        return "copilot"
    return raw or "unknown"


def host_title(host: str) -> str:
    return {
        "claude": "Claude Code",
        "codex": "Codex CLI",
        "cursor": "Cursor",
        "antigravity": "Antigravity",
        "windsurf": "Windsurf",
        "copilot": "GitHub Copilot",
    }.get(host, host.replace("-", " ").title())


def _format_bytes(value: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(max(0, value))
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} B"
            text = f"{size:.2f}".rstrip("0").rstrip(".")
            return f"{text} {unit}"
        size /= 1024
    return f"{value} B"


def _quantity(count: int, singular: str) -> str:
    return singular if count == 1 else f"{singular}s"


def _classify_stop(row: dict[str, Any]) -> str:
    identity = row.get("identity") if isinstance(row.get("identity"), dict) else {}
    parts = [
        str(identity.get("kind") or ""),
        str(identity.get("name") or ""),
        str(identity.get("executable") or ""),
        str(row.get("command") or ""),
        str(row.get("cwd") or ""),
    ]
    blob = " ".join(parts).lower()
    if "worktree" in blob or "git-worktree" in blob:
        return "worktree"
    if any(token in blob for token in ("dev-server", "devserver", "vite", "next", "webpack", "server")):
        return "server"
    if identity.get("kind") in {"process", "workload"} or row.get("pid") is not None:
        return "process"
    return "process"


def _impact_label(*, trashed_bytes: int, stopped: list[dict[str, Any]]) -> str:
    if trashed_bytes > 0:
        return _format_bytes(trashed_bytes)
    if not stopped:
        return "—"
    if len(stopped) == 1:
        kind = _classify_stop(stopped[0])
        if kind == "worktree":
            return "1 worktree"
        if kind == "server":
            return "1 server"
    count = len(stopped)
    return f"{count} {'proc' if count == 1 else 'procs'}"


def _load_session_docs(roots: list[Path]) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for root in roots:
        directory = root / ".trace" / "sessions"
        if not directory.is_dir():
            continue
        for path in directory.glob("*.json"):
            if "." in path.stem:
                continue
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if doc.get("session_id") != path.stem:
                continue
            docs.append({**doc, "project_root": str(root)})
    docs.sort(key=lambda row: row.get("ended_at") or row.get("started_at") or "", reverse=True)
    return docs


def _trash_bytes_by_session(roots: list[Path]) -> dict[tuple[str, str], int]:
    """Prefer verified cleanup_outcome known bytes; fall back to trash-ledger."""
    from .memory import default_memory_dir, read_events

    totals: dict[tuple[str, str], int] = defaultdict(int)
    memory_keys: set[tuple[str, str]] = set()
    seen_ops: set[str] = set()
    for root in roots:
        root_key = str(root)
        for event in read_events(default_memory_dir(root)):
            if event.get("event_type") != "cleanup_outcome":
                continue
            cleanup = event.get("cleanup") if isinstance(event.get("cleanup"), dict) else {}
            if cleanup.get("outcome") != "moved" or not cleanup.get("trash_destination"):
                continue
            if event.get("claim") not in {"observed", "verified"}:
                continue
            what = event.get("what") if isinstance(event.get("what"), dict) else {}
            if what.get("completeness") != "known":
                continue
            bytes_value = what.get("bytes")
            if not isinstance(bytes_value, int) or bytes_value <= 0:
                continue
            agent = event.get("agent") if isinstance(event.get("agent"), dict) else {}
            session_id = agent.get("session_id")
            if not session_id:
                continue
            op = cleanup.get("operation_id") or event.get("event_id")
            if op and op in seen_ops:
                continue
            if op:
                seen_ops.add(str(op))
            key = (root_key, str(session_id))
            totals[key] += bytes_value
            memory_keys.add(key)

        ledger = root / ".trace" / "trash-ledger.jsonl"
        if not ledger.is_file():
            continue
        for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("kind") != "trash_move":
                continue
            session_id = row.get("session_id")
            bytes_value = row.get("bytes_moved_to_trash")
            if not session_id or not isinstance(bytes_value, int) or bytes_value <= 0:
                continue
            key = (root_key, str(session_id))
            if key in memory_keys:
                continue
            totals[key] += bytes_value
    return dict(totals)


def _trash_item_rows(roots: list[Path]) -> list[dict[str, Any]]:
    from .memory import default_memory_dir, read_events

    rows: list[dict[str, Any]] = []
    seen_ops: set[str] = set()
    for root in roots:
        for event in read_events(default_memory_dir(root)):
            if event.get("event_type") != "cleanup_outcome":
                continue
            cleanup = event.get("cleanup") if isinstance(event.get("cleanup"), dict) else {}
            if cleanup.get("outcome") != "moved" or not cleanup.get("trash_destination"):
                continue
            if event.get("claim") not in {"observed", "verified"}:
                continue
            what = event.get("what") if isinstance(event.get("what"), dict) else {}
            if what.get("completeness") != "known":
                continue
            bytes_value = what.get("bytes")
            if not isinstance(bytes_value, int) or bytes_value <= 0:
                continue
            op = cleanup.get("operation_id") or event.get("event_id")
            if op and op in seen_ops:
                continue
            if op:
                seen_ops.add(str(op))
            agent = event.get("agent") if isinstance(event.get("agent"), dict) else {}
            project = event.get("project") if isinstance(event.get("project"), dict) else {}
            created = event.get("created") if isinstance(event.get("created"), dict) else {}
            rows.append({
                "event_id": event.get("event_id"),
                "project_root": str(root),
                "project_id": project.get("id"),
                "session_id": agent.get("session_id"),
                "host": normalize_host(agent.get("harness")),
                "at": created.get("at"),
                "bytes": bytes_value,
            })
    return rows


def compose_insights(
    roots: list[Path],
    *,
    project_names: dict[str, str] | None = None,
    recent_limit: int = 7,
) -> dict[str, Any]:
    """Return the Insights design payload for the given project roots."""
    names = project_names or {}
    docs = _load_session_docs(roots)
    trash_by_session = _trash_bytes_by_session(roots)
    trash_items = _trash_item_rows(roots)

    completed: list[dict[str, Any]] = []
    for doc in docs:
        if not doc.get("ended_at"):
            continue
        health = doc.get("health") if isinstance(doc.get("health"), dict) else {}
        host = normalize_host(doc.get("agent"))
        root = str(doc.get("project_root") or "")
        session_id = str(doc.get("session_id") or "")
        trashed_bytes = trash_by_session.get((root, session_id), 0)
        stopped = [row for row in (doc.get("stopped") or []) if isinstance(row, dict)]
        reliable = health.get("reliability") == "reliable" and health.get("score") is not None
        restored = bool(reliable and health.get("passed") is True)
        completed.append({
            "session_id": session_id,
            "project_root": root,
            "project_id": doc.get("project_id"),
            "project_name": names.get(root) or Path(root).name or str(doc.get("project_id") or "project"),
            "host": host,
            "host_title": host_title(host),
            "started_at": doc.get("started_at"),
            "ended_at": doc.get("ended_at"),
            "reliable": reliable,
            "restored": restored,
            "metrics": health.get("metrics") if isinstance(health.get("metrics"), list) else [],
            "stopped": stopped,
            "trashed_bytes": trashed_bytes,
            "impact": _impact_label(trashed_bytes=trashed_bytes, stopped=stopped),
            "outcome": "restored" if restored else "review",
        })

    restored_rows = [row for row in completed if row["restored"]]
    condition_counts: dict[str, int] = {key: 0 for key in CONDITION_ORDER}
    for row in completed:
        reliability = "reliable" if row["reliable"] else "partial"
        for metric in row["metrics"]:
            if not isinstance(metric, dict):
                continue
            metric_id = metric.get("id")
            if metric_id not in condition_counts:
                continue
            metric_reliability = metric.get("reliability") or reliability
            if metric_reliability != "reliable" or metric.get("off") is True:
                continue
            condition_counts[metric_id] += 1
    present_conditions = [key for key, count in condition_counts.items() if count > 0]
    condition_total = sum(condition_counts[key] for key in present_conditions)
    stopped_total = sum(len(row["stopped"]) for row in completed)
    trash_bytes_total = sum(item["bytes"] for item in trash_items)
    trash_count = len(trash_items)

    kpis: list[dict[str, Any]] = []
    if restored_rows:
        percent = int(round((len(restored_rows) / max(len(completed), 1)) * 100))
        kpis.append({
            "id": "baseline",
            "title": "Back to Baseline",
            "value": str(len(restored_rows)),
            "unit": _quantity(len(restored_rows), "session"),
            "detail": f"{percent}% pass rate",
        })
    if condition_total > 0:
        kpis.append({
            "id": "conditions",
            "title": "Conditions in Range",
            "value": str(condition_total),
            "unit": _quantity(condition_total, "reading"),
            "detail": " · ".join(CONDITION_LABELS[key] for key in present_conditions),
        })
    if stopped_total > 0:
        kpis.append({
            "id": "workloads",
            "title": "Workloads Stopped",
            "value": str(stopped_total),
            "unit": _quantity(stopped_total, "process"),
            "detail": "Verified during project work",
        })
    if trash_count > 0:
        kpis.append({
            "id": "trash",
            "title": "Moved to Trash",
            "value": _format_bytes(trash_bytes_total),
            "unit": f"{trash_count} {_quantity(trash_count, 'item')}",
            "detail": "Trashed after approval",
            "bytes": trash_bytes_total,
            "item_count": trash_count,
        })

    baseline = None
    if completed:
        percent = int(round((len(restored_rows) / len(completed)) * 100))
        baseline = {
            "restored": len(restored_rows),
            "completed": len(completed),
            "percent": percent,
            "healthy": percent >= 90,
            "subtitle": f"{len(restored_rows)} of {len(completed)} sessions returned cleanly",
        }

    completed_session_ids = {
        (row["project_root"], row["session_id"]) for row in completed if row["session_id"]
    }
    by_host: dict[str, dict[str, Any]] = {}
    for row in completed:
        bucket = by_host.setdefault(row["host"], {
            "host": row["host"],
            "title": row["host_title"],
            "sessions": 0,
            "trashed_bytes": 0,
        })
        bucket["sessions"] += 1
        bucket["trashed_bytes"] += int(row["trashed_bytes"] or 0)
    # Include trash attributed to a harness when no completed session already counted it.
    for item in trash_items:
        host = item["host"]
        if host == "unknown":
            continue
        session_id = item.get("session_id")
        if session_id and (item["project_root"], str(session_id)) in completed_session_ids:
            continue
        bucket = by_host.setdefault(host, {
            "host": host,
            "title": host_title(host),
            "sessions": 0,
            "trashed_bytes": 0,
        })
        bucket["trashed_bytes"] += int(item["bytes"])
    agents = sorted(
        (row for row in by_host.values() if row["host"] != "unknown"),
        key=lambda row: (-row["sessions"], row["title"]),
    )
    for agent in agents:
        agent["meta"] = (
            f"{agent['sessions']} {_quantity(agent['sessions'], 'session')} · "
            f"{_format_bytes(agent['trashed_bytes'])}"
        )

    session_outcomes = [{
        "session_id": row["session_id"],
        "project": row["project_name"],
        "project_id": row["project_id"],
        "project_root": row["project_root"],
        "host": row["host"],
        "host_title": row["host_title"],
        "outcome": row["outcome"],
        "outcome_label": "Restored" if row["outcome"] == "restored" else "Review",
        "impact": row["impact"],
        "trashed_bytes": row["trashed_bytes"],
        "stopped_count": len(row["stopped"]),
        "ended_at": row["ended_at"],
        "started_at": row["started_at"],
    } for row in completed]

    return {
        "kpis": kpis,
        "baseline": baseline,
        "agents": agents,
        "recent_outcomes": session_outcomes[:recent_limit],
        "session_outcomes": session_outcomes,
        "counts": {
            "sessions_completed": len(completed),
            "sessions_restored": len(restored_rows),
            "conditions_in_range": condition_total,
            "processes_stopped": stopped_total,
            "trash_items": trash_count,
            "trash_bytes": trash_bytes_total,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
