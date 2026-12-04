"""Situation-aware project guidance access for local agent integrations."""

from __future__ import annotations

import hashlib
import json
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


def _under(location: str, prefix: Path) -> bool:
    """True when an item's filesystem location is the prefix or inside it."""
    if not location.startswith("/"):
        return False
    path = Path(location).resolve()
    return path == prefix or prefix in path.parents


def get_project_guidance(
    project_path: str | Path,
    item_ids: list[str] | None = None,
    location_prefix: str | None = None,
) -> dict[str, Any]:
    """Return the project's current guidance for the agent to judge.

    Without ``item_ids`` this is a catalogue of every current item, one compact
    row each with the situations its recommendations cover. Trace does not
    rank or filter by meaning: the agent reads the catalogue, decides what
    applies to its task, and fetches those items in full by id.
    ``location_prefix`` is an exact path filter, not a relevance guess.
    """
    root, entry, memory_path = _configured_project(project_path)
    rows = current_items(read_events(memory_path), project_root=root)
    if location_prefix is not None:
        if not isinstance(location_prefix, str) or not location_prefix.strip():
            raise SchemaError("location_prefix must be a non-empty path")
        prefix = Path(location_prefix).expanduser()
        prefix = (prefix if prefix.is_absolute() else root / prefix).resolve()
        rows = [row for row in rows if _under(row.get("location", ""), prefix)]

    base = {"project_id": entry["id"], "project_path": str(root)}
    if item_ids is None:
        catalogue = [{
            "id": row["id"], "name": row["name"], "kind": row["kind"],
            "location": row["location"], "event_id": row["event_id"],
            "situations": [rec.get("situation", "") for rec in row.get("recommendations") or []],
        } for row in sorted(rows, key=lambda row: (row["name"], row["id"]))]
        return {**base, "count": len(catalogue), "catalogue": catalogue, "items": [], "missing": []}

    if not isinstance(item_ids, list) or not all(isinstance(i, str) and i.strip() for i in item_ids):
        raise SchemaError("item_ids must be a list of item ids from the catalogue")
    by_id = {row["id"]: row for row in rows}
    items = [{
        "id": row["id"], "name": row["name"], "kind": row["kind"],
        "location": row["location"], "event_id": row["event_id"],
        "recommendations": row.get("recommendations") or [],
    } for row in (by_id[i] for i in item_ids if i in by_id)]
    missing = [i for i in item_ids if i not in by_id]
    return {**base, "count": len(items), "catalogue": [], "items": items, "missing": missing}


def record_project_guidance(
    *, project_path: str | Path, item: dict[str, Any], recommendations: list[dict[str, Any]],
    claim: str, agent: str, session_id: str, base_event_id: str | None = None,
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
    if current and (item.get("location") != current["location"]):
        raise SchemaError("an item's location cannot change through guidance update; record and review identity explicitly")

    from datetime import datetime, timezone
    from uuid import uuid4

    event = {
        "schema_version": 2,
        "event_id": f"guidance-{uuid4().hex}",
        "event_type": "item_instruction",
        "what": {
            "id": item_id, "name": item.get("name"), "kind": item.get("kind"),
            "location": item.get("location"),
        },
        "recommendations": recommendations,
        "claim": claim,
        "agent": {"harness": agent, "session_id": session_id},
        "project": {"id": entry["id"], "consumers": entry.get("agents", [])},
        "created": {"at": datetime.now(timezone.utc).isoformat(),
                    "source": {"observed": "observed", "inferred": "inferred", "verified": "discovered"}[claim]},
        "correction_of": base_event_id,
    }
    if memory_path.suffix == ".jsonl":
        written = append_events(memory_path, [event])
    else:
        written = write_events_markdown(memory_path, [event])
    return {"ok": True, "project_id": entry["id"], "item_id": item_id, "event_id": written[0]["event_id"],
            "revision_of": base_event_id}


OUTCOMES = (
    "moved", "restored", "kept", "kept_always", "skipped", "failed",
    "nothing_to_clean", "tool_removed", "stopped", "stopped_default", "restarted",
)
STOP_OUTCOMES = {"stopped", "stopped_default", "restarted"}


def _noted_workload(root: Path, pid: int, session_id: str) -> dict[str, Any] | None:
    """Find a workload this project noted with trace_note_workload, newest session first."""
    from .session import workloads_file

    sessions = root / ".trace" / "sessions"
    preferred = workloads_file(root, session_id)
    files = [preferred] if preferred.is_file() else []
    if sessions.is_dir():
        others = [path for path in sessions.glob("*.workloads.json") if path != preferred]
        files += sorted(others, key=lambda path: path.stat().st_mtime, reverse=True)
    for path in files:
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("pid") == pid and row.get("started_at"):
                return row
    return None


def _process_identity(root: Path, item: dict[str, Any], pid: int | None, session_id: str) -> dict[str, str]:
    from .workloads import _executable

    if pid is not None:
        noted = _noted_workload(root, pid, session_id)
        if noted is None:
            raise SchemaError(
                f"no workload with pid {pid} was noted in this project; note long-running processes with "
                "trace_note_workload when you start them, or pass item.runtime_identity "
                "{kind, id, started_at, executable} yourself")
        executable = str(noted.get("executable") or "")
        if not executable.startswith("/"):  # notes written before executable was captured
            executable = _executable(str(noted.get("command") or ""))
            if not executable.startswith("/"):
                import shutil
                executable = shutil.which(executable) or "/unknown"
        return {"kind": "process", "id": str(pid), "started_at": str(noted["started_at"]),
                "executable": executable}
    identity = item.get("runtime_identity")
    if not identity:
        raise SchemaError(
            "a stopped/restarted outcome needs the process identity: pass workload_pid for a process "
            "noted with trace_note_workload, or item.runtime_identity {kind, id, started_at, executable}")
    return dict(identity)


def _still_running(identity: dict[str, str]) -> bool:
    if identity.get("kind") != "process":
        return False
    from .workloads import list_processes
    try:
        pid = int(identity["id"])
    except (KeyError, ValueError):
        return False
    return any(row.pid == pid and str(row.started_at) == identity.get("started_at")
               for row in list_processes())


def record_project_outcome(
    *, project_path: str | Path, item: dict[str, Any], outcome: str, summary: str,
    evidence: list[str], agent: str, session_id: str, can_go_when: str = "",
    workload_pid: int | None = None, trash_destination: str | None = None,
    tool: str | None = None, operation_id: str | None = None,
) -> dict[str, Any]:
    """Append a receipt for an action already completed elsewhere.

    The agent says what happened in its own words. Trace fills in what it
    already knows (a noted workload's identity, the runtime location, an
    idempotency key) and checks the claim against the machine: a stopped
    process must be gone, a moved path must be gone with its destination present.
    """
    root, entry, memory_path = _configured_project(project_path)
    if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
        raise SchemaError("item needs a stable id, name, kind, and location")
    if outcome not in OUTCOMES:
        raise SchemaError(f"outcome must be one of {', '.join(OUTCOMES)}")
    if not isinstance(summary, str) or not summary.strip():
        raise SchemaError("summary must say what happened")
    evidence = [value.strip() for value in evidence or [] if isinstance(value, str) and value.strip()]
    if not evidence:
        raise SchemaError("evidence must list at least one thing you checked, such as a command and its result")

    what = {key: item[key] for key in ("id", "name", "kind", "location", "bytes") if item.get(key) is not None}
    cleanup: dict[str, Any] = {"outcome": outcome}
    if outcome in STOP_OUTCOMES:
        identity = _process_identity(root, item, workload_pid, session_id)
        if outcome != "restarted" and _still_running(identity):
            raise SchemaError(f"process {identity['id']} started {identity.get('started_at')} is still running; "
                              "record the outcome after it has stopped")
        if what.get("location") and not str(what["location"]).startswith("runtime://"):
            cleanup["described_location"] = what["location"]
        what["location"] = f"runtime://{identity['kind']}/{identity['id']}"
        what["runtime_identity"] = identity
        cleanup["runtime_identity"] = identity
        what.pop("bytes", None)
    elif item.get("runtime_identity"):
        what["runtime_identity"] = item["runtime_identity"]
    if outcome == "moved":
        if not trash_destination:
            raise SchemaError("a moved outcome needs trash_destination, the path the item now has in the Trash")
        source = Path(str(what.get("location", ""))).expanduser()
        if str(what.get("location", "")).startswith("/") and source.exists():
            raise SchemaError(f"{source} still exists; record a moved outcome after the move")
        if not Path(trash_destination).expanduser().exists():
            raise SchemaError(f"trash_destination {trash_destination} does not exist")
        cleanup["trash_destination"] = trash_destination
    if outcome == "tool_removed":
        if not tool:
            raise SchemaError("a tool_removed outcome needs tool, the tool whose own removal command you ran")
        cleanup["tool"] = tool
    cleanup["operation_id"] = (operation_id or "").strip() or "op-" + hashlib.sha256(
        f"{item['id']}\0{outcome}\0{session_id}".encode("utf-8")).hexdigest()[:16]

    event_id = "mcp-outcome-" + hashlib.sha256(
        f"{entry['id']}\0{item['id']}\0{cleanup['operation_id']}".encode("utf-8")
    ).hexdigest()[:24]
    previous = next((event for event in read_events(memory_path) if event.get("event_id") == event_id), None)
    if previous:
        if previous.get("event_type") == "cleanup_outcome" \
                and (previous.get("what") or {}).get("id") == item["id"] \
                and (previous.get("cleanup") or {}).get("outcome") == outcome:
            return {"ok": True, "already_recorded": True, "project_id": entry["id"],
                    "item_id": item["id"], "event_id": event_id, "location": previous["what"].get("location")}
        raise SchemaError("operation_id already belongs to a different outcome receipt")

    from datetime import datetime, timezone

    event = {
        "schema_version": 1, "event_id": event_id, "event_type": "cleanup_outcome",
        "what": what, "action": outcome, "why": summary.strip(), "cleanup": cleanup,
        "claim": "verified", "agent": {"harness": agent, "session_id": session_id},
        "project": {"id": entry["id"], "consumers": entry.get("agents", [])},
        "created": {"at": datetime.now(timezone.utc).isoformat(), "source": "observed"},
        "can_go_when": can_go_when.strip() or "Nothing pending; this records a completed outcome.",
        "evidence_ids": evidence, "correction_of": None,
    }
    if memory_path.suffix == ".jsonl":
        written = append_events(memory_path, [event])
    else:
        written = write_events_markdown(memory_path, [event])
    return {"ok": True, "already_recorded": False, "project_id": entry["id"],
            "item_id": item["id"], "event_id": written[0]["event_id"], "location": what["location"]}


def _user_confirmed(sources) -> bool:
    return any(isinstance(source, str) and source.strip().lower().startswith("user:") for source in sources or [])


def _slug(text: str) -> str:
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60] or "resource"


# --- saved memory for resources the agent notes -------------------------------------------------------------
# A resource is recognised across sessions by what identifies it, never by wording: a listening port, the
# command it was started with (stored only as a hash), or its kind. Code returns the saved entry and refuses a
# contradiction of a user-confirmed one; the agent still decides everything else.

GENERIC_KINDS = {"", "process", "resource", "workload", "server"}


def _identity_file(root: Path) -> Path:
    return root / ".trace" / "resource-identities.json"


def _load_identities(root: Path) -> dict[str, dict]:
    try:
        data = json.loads(_identity_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _command_hash(command: str | None) -> str | None:
    """Hash of the command's program and its non-numeric, non-path arguments (a different port or pid does not change it)."""
    import re
    parts = str(command or "").split()
    if not parts:
        return None
    kept = [parts[0].rsplit("/", 1)[-1]] + [part for part in parts[1:] if not re.fullmatch(r"[-\w=.:]*\d+[-\w=.:]*", part)
                                              and not part.startswith("/")]
    return hashlib.sha256(" ".join(kept).encode()).hexdigest()[:16]


def _note_identity(note: dict[str, Any]) -> dict[str, Any]:
    from .session import listening_ports
    ports = set(note.get("ports") or [])
    try:
        ports |= set(listening_ports(int(note["pid"])))
    except (OSError, ValueError):
        pass
    kind = _slug(str(note.get("kind") or ""))
    return {"ports": sorted(ports), "kind": None if kind in GENERIC_KINDS else kind,
            "command": _command_hash(note.get("command"))}


def _save_identity(root: Path, item_id: str, identity: dict[str, Any], decision: str | None = None) -> None:
    from .core import atomic_write_text, exclusive_lock
    path = _identity_file(root)
    with exclusive_lock(path):
        data = _load_identities(root)
        data[item_id] = {**identity, **({"decision": decision} if decision else {})}
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def _entry_decision(item: dict[str, Any]) -> tuple[str | None, bool]:
    """(stop|keep|None, user_confirmed) from a resource entry's recommendations."""
    decision, confirmed = None, False
    for rec in item.get("recommendations") or []:
        text = str(rec.get("recommendation") or "").strip().lower()
        for word in ("stop", "keep"):
            if text.startswith(word + ":") or text == word:
                decision = word
        confirmed = confirmed or _user_confirmed(rec.get("sources"))
    return decision, confirmed


def saved_memory_for(root: Path, memory_path: Path, note: dict[str, Any]) -> list[dict[str, Any]]:
    """Saved resource memory that matches this noted resource, strongest match first."""
    events = read_events(memory_path)
    by_id = {event.get("event_id"): event for event in events}
    identities = _load_identities(root)
    now = _note_identity(note)
    found = []
    for item in current_items(events, project_root=root):
        if not str(item["id"]).startswith("resource:"):
            continue
        saved = identities.get(item["id"]) or {}
        strength = 0
        if set(now["ports"]) & set(saved.get("ports") or []):
            strength = 3
        elif now["command"] and now["command"] == saved.get("command"):
            strength = 2
        elif now["kind"] and now["kind"] == saved.get("kind"):
            strength = 1
        if not strength:
            continue
        decision, confirmed = _entry_decision(item)
        if decision is None:
            # An agent rewrote the entry in its own words; the last decision recorded for this resource still stands.
            decision = saved.get("decision") if saved.get("decision") in ("stop", "keep") else None
        date = str((by_id.get(item["event_id"], {}).get("created") or {}).get("at") or "")[:10]
        text = " ".join(str((item.get("recommendations") or [{}])[0].get("recommendation") or "").split())[:200]
        who = "user confirmed" if confirmed else "an earlier session recorded"
        if decision and confirmed:
            message = (f"Saved memory: user confirmed {decision} for this resource on {date}; follow it unless the "
                       f"user says otherwise. Pass memory_event_id={item['event_id']} to trace_record_resource_decision.")
        elif decision:
            message = (f"Saved memory: an earlier session decided {decision} for this resource on {date}; the user did "
                       f"not confirm it, so treat it as a starting point and check it. memory_event_id={item['event_id']}.")
        else:
            message = (f"Saved memory: {who} this guidance for this resource on {date}: \"{text}\". "
                       + ("Follow it unless the user says otherwise. " if confirmed else "Check it before relying on it. ")
                       + f"memory_event_id={item['event_id']}.")
        found.append({"memory_event_id": item["event_id"], "item_id": item["id"], "resource": item["name"],
                      "decision": decision, "user_confirmed": confirmed, "date": date, "text": text,
                      "message": message, "_strength": strength})
    found.sort(key=lambda row: -row["_strength"])
    for row in found:
        row.pop("_strength")
    return found


def saved_memory_for_pid(project_path: str | Path, pid: int, session_id: str | None = None) -> list[dict[str, Any]]:
    from .session import load_notes, resolve
    root, _, memory_path = _configured_project(project_path)
    _, identifier, aliases, _, _ = resolve(root, session_id)
    for name in dict.fromkeys([identifier, *aliases]):
        for note in reversed(load_notes(root, name)):
            if int(note["pid"]) == int(pid):
                return saved_memory_for(root, memory_path, note)
    return []


def record_resource_decision(
    *, project_path: str | Path, pid: int, decision: str, resource: str = "", reason: str = "",
    sources: list[str] | None = None, memory_event_id: str | None = None, agent: str = "unknown",
    session_id: str | None = None,
) -> dict[str, Any]:
    """Record what should happen to a noted resource at task end, in project memory, and link it to the session.

    Either reuse an existing memory entry (memory_event_id) or write one from resource/reason/sources.
    Code checks only that a decision exists and that a keep is backed by the user's own words.
    """
    from .session import record_decision, resolve, undecided
    if decision not in {"stop", "keep"}:
        raise SchemaError("decision must be 'stop' or 'keep'")
    root, _, memory_path = _configured_project(project_path)
    saved = saved_memory_for_pid(root, pid, session_id)
    confirmed = [row for row in saved if row["user_confirmed"]]
    new_words = _user_confirmed(sources) if not memory_event_id else False
    contradicting = [row for row in confirmed if row["decision"] and row["decision"] != decision]
    agreeing = [row for row in confirmed if row["decision"] == decision]
    if contradicting and not new_words:
        row = contradicting[0]
        raise SchemaError(
            f"Not recorded: saved memory for this resource ({row['resource']}, {row['date']}) says the user confirmed "
            f"{row['decision']}, and this call says {decision} without new words from the user. Follow the saved "
            f"memory (call again with memory_event_id={row['memory_event_id']}). If the user has just told you "
            f"otherwise, record their new words as a 'user:' source; that corrects the saved entry.")
    matched_item = saved[0] if saved else None
    if memory_event_id:
        events = read_events(memory_path)
        event = next((row for row in events if row.get("event_id") == memory_event_id), None)
        if event is None:
            raise SchemaError(f"memory_event_id {memory_event_id} is not in this project's memory")
        entry_sources = [source for rec in event.get("recommendations") or [] for source in rec.get("sources") or []]
        if decision == "keep" and not _user_confirmed(entry_sources):
            raise SchemaError("a keep needs a memory entry the user confirmed (a source starting with 'user:'); "
                              "ask the user or record the decision with their words as a 'user:' source")
        event_id = memory_event_id
        item_id = (event.get("what") or {}).get("id")
    elif agreeing and not new_words:
        # The saved user-confirmed entry already says this; follow it instead of writing a duplicate.
        event_id, item_id = agreeing[0]["memory_event_id"], agreeing[0]["item_id"]
    else:
        if not resource.strip() or not reason.strip():
            raise SchemaError("pass resource (what it is) and reason (why this decision), or memory_event_id")
        sources = [source for source in sources or [] if isinstance(source, str) and source.strip()]
        if decision == "keep" and not _user_confirmed(sources):
            raise SchemaError("a keep needs the user's own words as a source starting with 'user:'; "
                              "if the user has not clearly asked to leave it running after the task, ask them before recording a keep; "
                              "otherwise the decision is 'stop'")
        if not sources:
            raise SchemaError("pass at least one source: the user's words ('user: ...') or what you inspected")
        _, identifier, _, _, _ = resolve(root, session_id)
        # A matching saved entry is updated in place (a correction), never duplicated under a new name.
        item_id = matched_item["item_id"] if matched_item else f"resource:{_slug(resource)}"
        item_name = matched_item["resource"] if matched_item else resource.strip()
        current = next((row for row in current_items(read_events(memory_path), project_root=root)
                        if row.get("id") == item_id), None)
        written = record_project_guidance(
            project_path=root,
            item={"id": item_id, "name": item_name, "kind": "runtime resource", "location": str(root)},
            recommendations=[{
                "situation": f"When {item_name} is started in this project and the task is finished",
                "recommendation": f"{decision}: {reason.strip()}", "scope": "this project",
                "conditions": [], "rechecks": ["the process is the one this session started"],
                "evidence": reason.strip(), "sources": sources,
            }],
            claim="observed", agent=agent, session_id=identifier,
            base_event_id=current["event_id"] if current else None,
        )
        event_id = written["event_id"]
    identifier, notes = record_decision(root, pid, outcome=decision, event_id=event_id, session_id=session_id)
    if item_id:
        note = next((row for row in reversed(notes) if int(row["pid"]) == int(pid)), None)
        if note:
            _save_identity(root, item_id, _note_identity(note), decision)
    remaining = [int(row["pid"]) for row in undecided(notes)]
    followed = " Followed the saved memory." if (agreeing and not new_words and not memory_event_id) else ""
    return {"ok": True, "session_id": identifier, "pid": int(pid), "decision": decision, "event_id": event_id,
            "undecided": remaining, "saved_memory": saved,
            "detail": ("Recorded." + followed + " " + ("Stop it before your final answer." if decision == "stop" else "Leave it running and tell the user.")
                       + (f" Still undecided: {', '.join(map(str, remaining))}." if remaining else ""))}
