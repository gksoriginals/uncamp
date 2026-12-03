"""Local stdio MCP adapter for Trace agent workflows and project records.

Project setup and memory lifecycle tools manage Trace-owned project state.
The agent still uses native OS tools for project resource actions.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .guidance import _configured_project, get_project_guidance, record_project_guidance, record_project_outcome
from .core import SchemaError
from .memory import current_items, read_events


mcp = MCPServer(
    "Trace",
    instructions=(
        "Trace provides project setup/removal, project status, session/workload bookkeeping, "
        "preferences, review, and shared project guidance. Use these tools for Trace records. "
        "The memory-clear tool moves only the explicitly named project's memory directory to "
        "macOS Trash. Other project resource actions remain with the agent's native OS tools."
    ),
)


class RuntimeIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(description="Runtime kind, such as process or container.")
    id: str = Field(description="Native id, such as the pid or container id.")
    started_at: str | None = Field(default=None, description="Start time as the OS reports it. Required for a process, so a reused pid is not mistaken for it.")
    executable: str | None = Field(default=None, description="Absolute executable path. Required for a process.")
    name: str | None = None


class ItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(description="Stable project-specific identity for this resource.")
    name: str = Field(description="Readable resource name from project context.")
    kind: str = Field(description="Descriptive project-specific resource label; not a global enum.")
    location: str = Field(description="Exact project scope or resource identity.")
    bytes: int | None = Field(default=None, description="Known measured bytes, if relevant to this resource.")
    runtime_identity: RuntimeIdentity | None = Field(default=None, description="Native identity of a runtime resource. For a process you noted with trace_note_workload, pass workload_pid instead and Trace fills this in.")


class RecommendationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    situation: str = Field(description="When or in what situation this recommendation is relevant.")
    recommendation: str = Field(description="What the agent should consider doing in that situation.")
    scope: str = Field(description="Project/resource scope where this recommendation applies.")
    conditions: list[str] = Field(default_factory=list, description="Conditions required for applicability.")
    rechecks: list[str] = Field(default_factory=list, description="Current facts the agent must verify before acting.")
    evidence: str = Field(description="Why this recommendation is supported by inspected project facts.")
    sources: list[str] = Field(description="Project files, user instructions, or evidence identifiers supporting it.")


class CatalogueRow(BaseModel):
    id: str
    name: str
    kind: str
    location: str
    event_id: str
    situations: list[str] = Field(description="The situation of each recommendation this item holds.")


class GuidanceItem(BaseModel):
    id: str
    name: str
    kind: str
    location: str
    event_id: str
    recommendations: list[RecommendationInput]


class GuidanceResponse(BaseModel):
    project_id: str
    project_path: str
    count: int
    catalogue: list[CatalogueRow] = Field(description="Every current item (filtered only by location_prefix) when item_ids was not given.")
    items: list[GuidanceItem] = Field(description="Full recommendations for the requested item_ids.")
    missing: list[str] = Field(description="Requested item_ids that are not current items.")


class RecordResponse(BaseModel):
    ok: bool
    project_id: str
    item_id: str
    event_id: str
    revision_of: str | None


class OutcomeResponse(BaseModel):
    ok: bool
    already_recorded: bool
    project_id: str
    item_id: str
    event_id: str
    location: str | None = Field(default=None, description="The location Trace stored, such as runtime://process/<pid> for a stopped process.")


class ProjectStatus(BaseModel):
    project_id: str
    project_path: str
    mode: str
    preferences: dict
    items: list[dict]


class SessionStatus(BaseModel):
    project_path: str
    session_id: str | None
    session: dict | None
    unattributed_cli_calls: int


class WorkloadReceipt(BaseModel):
    ok: bool
    session_id: str
    count: int
    workloads: list[dict]


class PreferenceReceipt(BaseModel):
    ok: bool
    preferences: dict


class ReviewResponse(BaseModel):
    project_path: str
    mode: str
    items: list[dict]
    coverage: dict
    reconcile_hint: dict | None
    setup_cues: list[dict] = Field(default_factory=list)
    standing_approvals: list[dict] = Field(default_factory=list)
    trash_only_copy_risks: dict = Field(default_factory=dict)


class InsightsResponse(BaseModel):
    project_path: str
    insights: dict


class SetupCueResponse(BaseModel):
    ok: bool
    queued: bool
    changed_path: str | None = None


class ProjectLifecycleResponse(BaseModel):
    ok: bool
    project_path: str
    status: str
    actions: list[str] = Field(default_factory=list)
    retained_records: list[str] = Field(default_factory=list)
    trash_path: str | None = None


MCPHost = Literal["codex", "cursor", "claude"]


class PreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["default", "record_only"] | None = None
    keep_workload_kind: str | None = None
    suppress_location: str | None = None
    suppress_item_id: str | None = None
    unsuppress_location: str | None = None
    unsuppress_item_id: str | None = None


@mcp.tool(name="trace_setup_project", title="Set up Trace for a project",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def trace_setup_project(project_path: str, agent: MCPHost, mode: Literal["local", "standard"] = "local") -> ProjectLifecycleResponse:
    """Install Trace's project rule and project registration for the current agent.

    This does not install or change global coding-agent plugins. Use the app's
    Setup instructions for that first-time host installation.
    """
    try:
        from .cli_contract import configure_project
        from .preferences import load_preferences
        from .project_root import default_index_path
        root = Path(project_path).expanduser().resolve(strict=True)
        existing_agents = load_preferences(root).get("agents", [])
        hosts = sorted({str(host) for host in existing_agents if str(host) in {"codex", "cursor", "claude"}} | {agent})
        actions = configure_project(Path.home(), root, hosts, mode, index_path=default_index_path())
        return ProjectLifecycleResponse(ok=True, project_path=str(root), status="configured", actions=actions)
    except (SchemaError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_remove_project", title="Remove Trace from a project",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False))
def trace_remove_project(project_path: str) -> ProjectLifecycleResponse:
    """Remove Trace's project wiring and app registration; keep project memories and session history."""
    try:
        from .cli_contract import unconfigure_project
        from .project_root import default_index_path
        root, _, _ = _configured_project(project_path)
        actions = unconfigure_project(Path.home(), root, index_path=default_index_path())
        return ProjectLifecycleResponse(
            ok=True, project_path=str(root), status="removed",
            actions=actions, retained_records=[str(root / ".trace" / "memory"), str(root / ".trace" / "sessions")],
        )
    except (SchemaError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_clear_project_memory", title="Clear project memories",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False))
def trace_clear_project_memory(project_path: str) -> ProjectLifecycleResponse:
    """Move only this configured project's Item / Actions memory directory to macOS Trash.

    Project setup, preferences, session history, global Trace records, and other
    projects are preserved. The request must explicitly ask to clear this
    project's memories; the tool never permanently deletes the directory.
    """
    try:
        from .trash import fingerprint, move_to_trash
        root, entry, memory = _configured_project(project_path)
        expected = root / ".trace" / "memory"
        if memory != expected.resolve():
            raise SchemaError("memory is stored at a nonstandard project path; refusing to clear an ambiguous location")
        relative = ".trace/memory"
        if not expected.exists() and not expected.is_symlink():
            return ProjectLifecycleResponse(ok=True, project_path=str(root), status="already_clear")
        destination = move_to_trash(
            root, relative, consent=[relative], expected_fingerprint=fingerprint(expected),
            mode="macos", enforce_project_mode=False, enforce_git_guards=False, allow_trace_records=True,
        )
        return ProjectLifecycleResponse(ok=True, project_path=str(root), status="moved_to_trash",
                                        actions=[f"moved project memory to macOS Trash: {expected}"],
                                        trash_path=str(destination))
    except (SchemaError, OSError, ValueError, RuntimeError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_record_setup_change", title="Record setup change",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def trace_record_setup_change(project_path: str, changed_path: str, host: str = "unknown",
                              session_id: str = "") -> SetupCueResponse:
    """Queue a project-relative setup file change for agent review; reads no file and performs no action."""
    try:
        root, _, _ = _configured_project(project_path)
        from .record_queue import enqueue_setup_review
        record = enqueue_setup_review(root, changed_path=changed_path, host=host, session_id=session_id)
        return SetupCueResponse(ok=record is not None, queued=record is not None,
                                changed_path=(record or {}).get("meta", {}).get("changed_path"))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_get_project_status", title="Get project status",
          annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def trace_get_project_status(project_path: str) -> ProjectStatus:
    """Read the configured project's mode, preferences, and current Item / Actions."""
    try:
        root, entry, memory = _configured_project(project_path)
        from .preferences import load_preferences
        rows = current_items(read_events(memory), project_root=root)
        prefs = load_preferences(root)
        return ProjectStatus(project_id=entry["id"], project_path=str(root),
                             mode=prefs["mode"], preferences=prefs, items=rows)
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_get_session_status", title="Get session status",
          annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def trace_get_session_status(project_path: str, session_id: str | None = None) -> SessionStatus:
    """Read a project's current or named Trace session and usage summary."""
    try:
        root, _, _ = _configured_project(project_path)
        from .session_lifecycle import resolve
        from .session import read_session, session_file
        from .usage_tracking import latest_session_id, unattributed_cli_count
        root, identifier, _, _, _ = resolve(root, session_id)
        if session_id is None:
            latest = latest_session_id(root)
            active = identifier if session_file(root, identifier).is_file() and not read_session(root, identifier).get("ended_at") else None
            identifier = active or latest
        return SessionStatus(project_path=str(root), session_id=identifier,
                             session=read_session(root, identifier) if identifier else None,
                             unattributed_cli_calls=unattributed_cli_count(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_note_workload", title="Record session workload",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def trace_note_workload(project_path: str, pid: int, session_id: str | None = None,
                        kind: str = "process", reason: str = "", keep: bool = False) -> WorkloadReceipt:
    """Record a live session-owned PID for the agent's end-of-task review."""
    try:
        root, _, _ = _configured_project(project_path)
        from .session_lifecycle import _open_session, resolve
        from .core import atomic_write_text, exclusive_lock
        from .session import read_session, session_file, workloads_file
        root, identifier, _, anchor, processes = resolve(root, session_id)
        matches = [p for p in processes if p.pid == pid]
        if processes and not matches:
            raise SchemaError(f"workload {pid} is not a live process in this project session")
        current = matches[0] if matches else None
        note = {"pid": pid, "kind": kind, "ppid": current.ppid if current else 0,
                "pgid": current.pgid if current else 0, "started_at": current.started_at if current else "",
                "cwd": current.cwd if current else "", "command": current.command if current else ""}
        if current:
            from .workloads import executable_path
            note["executable"] = executable_path(pid, current.command)
        if not processes:
            note["unverified"] = True
        if keep:
            note["keep"] = True
        if reason.strip() and keep:
            note["reason"] = reason.strip()
        path = workloads_file(root, identifier)
        with exclusive_lock(session_file(root, identifier)):
            previously_open = session_file(root, identifier).is_file() and not read_session(root, identifier).get("ended_at")
            document = (_open_session(root, session_id=identifier, project_id=root.name, late_open=True,
                                      host_anchor=anchor, require_host_link=True, process_rows=processes, reopen=True)
                        if not previously_open or processes else read_session(root, identifier))
            existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
            key = lambda row: (row.get("pid"), row.get("started_at"), row.get("pgid"))
            combined = {key(row): row for row in [*existing, note]}
            atomic_write_text(path, json.dumps(list(combined.values()), indent=2) + "\n")
        return WorkloadReceipt(ok=True, session_id=identifier, count=len(combined), workloads=list(combined.values()))
    except (SchemaError, OSError, ValueError, TypeError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_finish_session", title="Finish Trace session",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True))
def trace_finish_session(project_path: str, session_id: str | None = None) -> SessionStatus:
    """Close the current Trace record after native cleanup. Does not stop workloads."""
    try:
        from .session_lifecycle import close_session, resolve
        from .session import session_file
        from .usage_tracking import unattributed_cli_count

        root, _, memory = _configured_project(project_path)
        root, identifier, aliases, anchor, live = resolve(root, session_id)
        document = None
        if session_file(root, identifier).is_file():
            stops = {}
            for event in read_events(memory):
                if event.get("event_type") != "cleanup_outcome" or event.get("claim") != "verified":
                    continue
                if (event.get("agent") or {}).get("session_id") != identifier:
                    continue
                cleanup = event.get("cleanup") or {}
                identity = cleanup.get("runtime_identity") or {}
                if cleanup.get("outcome") != "stopped" or identity.get("kind") != "process":
                    continue
                pid, started_at = str(identity.get("id", "")), identity.get("started_at")
                if not pid.isdecimal() or not isinstance(started_at, str):
                    continue
                key = (int(pid), started_at)
                stops[key] = {**identity, "pid": key[0], "kind": event["what"]["kind"]}
            document = close_session(root, session_id=identifier, aliases=aliases,
                                     host_anchor=anchor, stop=False, live=live, verified_stops=stops)
        return SessionStatus(project_path=str(root), session_id=identifier,
                             session=document, unattributed_cli_calls=unattributed_cli_count(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_get_project_preferences", title="Get project preferences",
          annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def trace_get_project_preferences(project_path: str) -> PreferenceReceipt:
    """Read Trace preferences for a configured project."""
    try:
        root, _, _ = _configured_project(project_path)
        from .preferences import load_preferences
        return PreferenceReceipt(ok=True, preferences=load_preferences(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_review_project", title="Review project records",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
def trace_review_project(project_path: str, session_id: str | None = None, drain_cues: bool = True) -> ReviewResponse:
    """Review current project memory, reconcile hints, coverage, and queued setup cues; does not scan or act."""
    try:
        from .approvals import approvals_from_event, load_project_approvals
        from .coverage_ledger import coverage_summary, record_pass
        from .session_lifecycle import close_abandoned, resolve
        from .record_queue import consume_pending
        from .preferences import peek_reconcile, read_mode
        from .trash import open_only_copy_risks
        root, _, memory = _configured_project(project_path)
        _, identifier, _, _, _ = resolve(root, session_id)
        close_abandoned(root, exclude=identifier)
        cues = consume_pending(root) if drain_cues else []
        if cues:
            record_pass(root, drained=cues, source="mcp_review", status="completed")
        events = read_events(memory)
        by_id = {row.get("event_id"): row for row in events}
        items = [{**row, "approvals": approvals_from_event(by_id.get(row.get("event_id")))}
                 for row in current_items(events, project_root=root)]
        return ReviewResponse(project_path=str(root), mode=read_mode(root), items=items,
                              coverage=coverage_summary(root), reconcile_hint=peek_reconcile(root),
                              setup_cues=cues, standing_approvals=load_project_approvals(root),
                              trash_only_copy_risks=open_only_copy_risks(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_get_project_insights", title="Get project insights",
          annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def trace_get_project_insights(project_path: str) -> InsightsResponse:
    """Read Trace's current project-level outcome and resource insights."""
    try:
        root, _, _ = _configured_project(project_path)
        from .insights import compose_insights
        result = compose_insights([root], project_names={str(root): root.name})
        return InsightsResponse(project_path=str(root), insights=result)
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_update_project_preferences", title="Update project preferences",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
def trace_update_project_preferences(project_path: str, update: PreferenceUpdate) -> PreferenceReceipt:
    """Update Trace mode, keep-kind preferences, or item suppressions for a configured project."""
    try:
        root, _, _ = _configured_project(project_path)
        from .preferences import (keep_workload_kind, load_preferences, suppress, unsuppress, write_mode)
        data = update.model_dump(exclude_none=True)
        if data.get("mode"):
            write_mode(root, data["mode"])
        if data.get("keep_workload_kind"):
            keep_workload_kind(root, data["keep_workload_kind"])
        if data.get("suppress_location"):
            suppress(root, location=data["suppress_location"], what_id=data.get("suppress_item_id"))
        if data.get("unsuppress_location") or data.get("unsuppress_item_id"):
            unsuppress(root, location=data.get("unsuppress_location"), what_id=data.get("unsuppress_item_id"))
        if not data:
            raise SchemaError("provide at least one preference change")
        return PreferenceReceipt(ok=True, preferences=load_preferences(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(
    name="trace_get_project_guidance",
    title="Get project guidance",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def trace_get_project_guidance(
    project_path: str,
    item_ids: list[str] | None = None,
    location_prefix: str | None = None,
) -> GuidanceResponse:
    """Read the project's shared guidance. Trace does not judge relevance; you do.

    Call without item_ids to get the catalogue: every current item with its
    id, location and the situations its recommendations cover. Decide which
    items bear on your task, then call again with those item_ids for their full
    recommendations (situation, recommendation, scope, conditions, rechecks,
    evidence, sources). location_prefix narrows the catalogue to items whose
    path is under that directory (exact match, absolute or project-relative).
    An empty catalogue means the project has no guidance yet. Guidance is
    advisory: recheck it against current evidence; it never grants permission.
    """
    try:
        return GuidanceResponse(**get_project_guidance(project_path, item_ids, location_prefix))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(
    name="trace_record_project_guidance",
    title="Record project guidance",
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False,
        idempotent_hint=False, open_world_hint=False,
    ),
)
def trace_record_project_guidance(
    project_path: str,
    item: ItemInput,
    recommendations: list[RecommendationInput],
    claim: Literal["observed", "inferred", "verified"],
    agent: str,
    session_id: str,
    base_event_id: str | None = None,
) -> RecordResponse:
    """Record verified, scoped project learning or a compare-and-swap revision.

    Pass the current event id returned by trace_get_project_guidance when
    revising an existing item. A stale revision is rejected. This records
    guidance only; it does not authorize or perform resource actions.
    """
    try:
        return RecordResponse(**record_project_guidance(
            project_path=project_path,
            item=item.model_dump(exclude_none=True),
            recommendations=[row.model_dump() for row in recommendations],
            claim=claim,
            agent=agent,
            session_id=session_id,
            base_event_id=base_event_id,
        ))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(
    name="trace_record_verified_outcome",
    title="Record verified outcome",
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False,
        idempotent_hint=True, open_world_hint=False,
    ),
)
def trace_record_verified_outcome(
    project_path: str,
    session_id: str,
    agent: str,
    item: ItemInput,
    outcome: Literal[
        "moved", "restored", "kept", "kept_always", "skipped", "failed",
        "nothing_to_clean", "tool_removed", "stopped", "stopped_default", "restarted",
    ],
    summary: Annotated[str, Field(description="What happened and why, in your own words. Any length.")],
    evidence: Annotated[list[str], Field(min_length=1, description="What you checked to confirm it, such as a command and its result. At least one.")],
    can_go_when: Annotated[str, Field(description="Optional: when this record stops mattering.")] = "",
    workload_pid: Annotated[int | None, Field(description="For stopped/restarted: the pid you noted with trace_note_workload. Trace fills in the process identity and runtime location from that note.")] = None,
    trash_destination: Annotated[str | None, Field(description="Required for moved: where the item now is in the Trash.")] = None,
    tool: Annotated[str | None, Field(description="Required for tool_removed: the tool whose own removal command you ran.")] = None,
    operation_id: Annotated[str | None, Field(description="Optional idempotency key; Trace derives one when omitted.")] = None,
) -> OutcomeResponse:
    """Record an action you already completed (stop, Trash move, tool removal, keep...).

    This writes the receipt only; it never performs the action. Describe what
    happened in summary and what you checked in evidence. Trace fills in what it
    already knows and checks the claim: a stopped process must no longer be
    running, and a moved path must be gone with its Trash destination present.
    Retrying with the same item, outcome and session returns the existing receipt.
    """
    try:
        return OutcomeResponse(**record_project_outcome(
            project_path=project_path, item=item.model_dump(exclude_none=True),
            outcome=outcome, summary=summary, evidence=evidence, can_go_when=can_go_when,
            workload_pid=workload_pid, trash_destination=trash_destination, tool=tool,
            operation_id=operation_id, agent=agent, session_id=session_id,
        ))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


if __name__ == "__main__":
    mcp.run(transport="stdio")
