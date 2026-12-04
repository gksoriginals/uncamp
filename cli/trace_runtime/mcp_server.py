"""Local stdio MCP adapter for Trace agent workflows and project records.

Project setup and memory lifecycle tools manage Trace-owned project state.
The agent still uses native OS tools for project resource actions.
"""

from __future__ import annotations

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
        "Trace provides project setup/removal, per-project memory (guidance and outcomes), "
        "workload notes, preferences, and two mechanics: stopping a noted workload after an "
        "identity check, and moving an approved path to macOS Trash after safety checks. "
        "The agent makes every decision; Trace never decides what to keep or stop."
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
    workloads: list[dict] = Field(default_factory=list, description="Workloads noted in this session.")
    still_running: list[int] = Field(default_factory=list, description="PIDs of noted workloads still running.")
    reminder: str = ""


class StopResponse(BaseModel):
    pid: int
    session_id: str
    stopped: bool
    gone: bool
    also_stopped: list[int] = Field(default_factory=list, description="Child processes of the workload that were stopped with it.")
    detail: str


class TrashResponse(BaseModel):
    status: Literal["moved_to_trash", "would_retire"]
    path: str
    trash_destination: str | None = None
    fingerprint: str
    detail: str


class WorkloadReceipt(BaseModel):
    ok: bool
    session_id: str
    count: int
    workloads: list[dict]
    pid: int | None = None
    saved_memory: list[dict] = Field(default_factory=list)
    detail: str = ""


class PreferenceReceipt(BaseModel):
    ok: bool
    preferences: dict


class ReviewResponse(BaseModel):
    project_path: str
    mode: str
    suppressions: list[dict] = Field(default_factory=list)
    items: list[dict]
    standing_approvals: list[dict] = Field(default_factory=list)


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
    suppress_location: str | None = None
    suppress_item_id: str | None = None
    unsuppress_location: str | None = None
    unsuppress_item_id: str | None = None


@mcp.tool(name="trace_setup_project", title="Set up Trace for a project",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def trace_setup_project(project_path: str, agent: MCPHost, mode: Literal["local", "standard"] = "local") -> ProjectLifecycleResponse:
    """Install Trace's project rule and project registration for the current agent.

    This does not install or change global coding-agent plugins. Run
    scripts/setup.py install from the Trace source for host installation.
    """
    try:
        from .setup import configure_project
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
    """Remove Trace's project wiring and registration; keep project memories and session history."""
    try:
        from .setup import unconfigure_project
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
    """Read the caller's current or named Trace session and the workloads noted in it."""
    try:
        root, _, _ = _configured_project(project_path)
        from .session import load_notes, read_session, resolve, session_file
        root, identifier, aliases, _, _ = resolve(root, session_id)
        document = read_session(root, identifier) if session_file(root, identifier).is_file() else None
        notes = [row for name in dict.fromkeys([identifier, *aliases]) for row in load_notes(root, name)]
        return SessionStatus(project_path=str(root), session_id=identifier, session=document, workloads=notes)
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_note_workload", title="Note a resource you started",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def trace_note_workload(project_path: str, pid: int | None = None, port: int | None = None,
                        session_id: str | None = None, kind: str = "process", reason: str = "") -> WorkloadReceipt:
    """Note something you started that keeps running after its command: pass its pid, or the port it listens on.

    Call it right after launch; the first note opens the session. Notes record facts only. Every noted
    resource needs an end-of-task decision (trace_record_resource_decision) before trace_finish_session
    will close the session. Never assume a keep.

    The response lists any saved project memory for the same resource (same port, command or kind) in
    `saved_memory` and `detail`. If it says the user confirmed a keep or a stop, follow it unless the user
    says otherwise now.
    """
    try:
        root, _, _ = _configured_project(project_path)
        from .session import listening_pid, note_workload
        if pid is None:
            if port is None:
                raise SchemaError("pass the pid you started, or the port it listens on")
            pid = listening_pid(port)
        identifier, notes = note_workload(root, pid, session_id=session_id, kind=kind, reason=reason, port=port)
        from .guidance import saved_memory_for_pid
        saved = saved_memory_for_pid(root, pid, identifier)
        detail = " ".join(row["message"] for row in saved[:2])
        return WorkloadReceipt(ok=True, session_id=identifier, count=len(notes), workloads=notes, pid=pid,
                               saved_memory=saved, detail=detail)
    except (SchemaError, OSError, ValueError, TypeError) as exc:
        raise ToolError(str(exc)) from exc


class DecisionReceipt(BaseModel):
    ok: bool
    session_id: str
    pid: int
    decision: str
    event_id: str
    undecided: list[int] = Field(default_factory=list)
    saved_memory: list[dict] = Field(default_factory=list)
    detail: str = ""


@mcp.tool(name="trace_record_resource_decision", title="Record what happens to a resource at task end",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False))
def trace_record_resource_decision(
    project_path: str,
    pid: int,
    decision: Literal["stop", "keep"],
    resource: Annotated[str, Field(description="What it is, in project terms, such as the app's dev server.")] = "",
    reason: Annotated[str, Field(description="Why this decision, from what you checked or what the user said.")] = "",
    sources: Annotated[list[str] | None, Field(description="The user's words as 'user: ...', and/or what you inspected. A keep needs a 'user:' source.")] = None,
    memory_event_id: Annotated[str | None, Field(description="Reuse an existing memory entry that covers this resource instead of writing a new one.")] = None,
    agent: str = "unknown",
    session_id: str | None = None,
) -> DecisionReceipt:
    """Record the end-of-task decision for a resource you noted, in project memory.

    You decide: stop it when the work is done, or keep it only when the user asked to leave it
    running after the task (their words as a 'user:' source; ask them first if unclear, since a request
    to see it running during the task is not a keep) or a memory entry the user confirmed says so. Recording the
    same resource again revises its memory entry, which is how a user correction is saved.

    A decision that contradicts a saved entry the user confirmed is refused unless the call carries new
    words from the user as a 'user:' source; that corrects the saved entry. If a saved user-confirmed entry
    already says the same, it is followed and no new entry is written.
    """
    try:
        from .guidance import record_resource_decision
        return DecisionReceipt(**record_resource_decision(
            project_path=project_path, pid=pid, decision=decision, resource=resource, reason=reason,
            sources=sources, memory_event_id=memory_event_id, agent=agent, session_id=session_id))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_finish_session", title="Finish Trace session",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True))
def trace_finish_session(project_path: str, session_id: str | None = None) -> SessionStatus:
    """Close the session record and report which noted resources are still running. Stops nothing.

    It refuses to close while any noted resource has no recorded decision, and says which ones;
    record them with trace_record_resource_decision, then call it again. A resource still running
    here should stay only if its decision is keep; otherwise stop it before replying.
    """
    try:
        root, _, _ = _configured_project(project_path)
        from .session import finish_session
        identifier, document = finish_session(root, session_id)
        workloads = (document or {}).get("workloads", [])
        running = [row["pid"] for row in workloads if row.get("running")]
        unkept = [row["pid"] for row in workloads if row.get("running")
                  and (row.get("decision") or {}).get("outcome") != "keep"]
        reminder = ("Still running although the decision is stop: " + ", ".join(map(str, unkept))
                    + ". Stop them with trace_stop_workload before your final answer.") if unkept else ""
        return SessionStatus(project_path=str(root), session_id=identifier, session=document,
                             workloads=workloads, still_running=running, reminder=reminder)
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_stop_workload", title="Stop a noted workload",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False))
def trace_stop_workload(project_path: str, pid: int, session_id: str | None = None,
                        grace_seconds: float = 5.0) -> StopResponse:
    """Stop a workload noted in this session: recheck its identity, SIGTERM it and its children, wait, then SIGKILL.

    Use it when your decision for the workload is to stop it and the project has no better
    native stop. Refuses a PID that was not noted or whose identity changed. Record the
    result afterwards with trace_record_verified_outcome (outcome stopped, workload_pid).
    """
    try:
        root, _, _ = _configured_project(project_path)
        from .session import stop_noted_workload
        return StopResponse(**stop_noted_workload(root, pid, session_id=session_id, grace_seconds=grace_seconds))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_move_to_trash", title="Move an approved path to the Trash",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False))
def trace_move_to_trash(project_path: str, path: str, user_approval: str = "",
                        expected_fingerprint: str | None = None) -> TrashResponse:
    """Move one exact path inside the project to macOS Trash after safety checks. Never deletes permanently.

    user_approval is the user's own words approving this exact path (or leave it empty when a
    stored exact approval covers it). Refuses protected paths, Trace state, paths outside the
    project, tracked or dirty git paths, linked worktrees, suppressed items, and a fingerprint
    that changed. In record_only mode nothing moves and the status is would_retire.
    """
    try:
        import os
        from .approvals import exact_item_approved, load_project_approvals
        from .preferences import read_mode
        from .trash import fingerprint, move_to_trash
        root, _, _ = _configured_project(project_path)
        raw = Path(path).expanduser()
        raw = raw if raw.is_absolute() else root / raw
        target = Path(os.path.abspath(raw)).parent.resolve() / Path(os.path.abspath(raw)).name
        try:
            relative = str(target.relative_to(root.resolve()))
        except ValueError:
            raise SchemaError(f"outside-selected-project: {path}")
        if relative in ("", "."):
            raise SchemaError("refusing to move the project root")
        if not target.exists() and not target.is_symlink():
            raise SchemaError(f"missing: {relative}")
        current = fingerprint(target)
        if expected_fingerprint and expected_fingerprint != current:
            raise SchemaError(f"fingerprint-mismatch: {relative}")
        if read_mode(root) == "record_only":
            return TrashResponse(status="would_retire", path=str(target), fingerprint=current,
                                 detail="record_only project: nothing moved. Report this as Would retire.")
        if not user_approval.strip() and not exact_item_approved(
                target, expected_fingerprint=current, approvals=load_project_approvals(root)):
            raise SchemaError("explicit user approval for this exact path is required (pass the user's words as user_approval)")
        fake_root = os.environ.get("TRACE_TRASH_ROOT")
        destination = move_to_trash(root, relative, consent=[relative], expected_fingerprint=current,
                                    mode="eval" if fake_root else "macos",
                                    trash_root=Path(fake_root) if fake_root else None)
        return TrashResponse(status="moved_to_trash", path=str(target), trash_destination=str(destination),
                             fingerprint=current, detail="Moved to the Trash. Record it with trace_record_verified_outcome (outcome moved, trash_destination).")
    except (SchemaError, OSError, ValueError, RuntimeError) as exc:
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
          annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def trace_review_project(project_path: str) -> ReviewResponse:
    """Read the project's mode, suppressions, current memory items with their approvals, and standing approvals."""
    try:
        from .approvals import approvals_from_event, load_project_approvals
        from .preferences import load_suppressions, read_mode
        root, _, memory = _configured_project(project_path)
        events = read_events(memory)
        by_id = {row.get("event_id"): row for row in events}
        items = [{**row, "approvals": approvals_from_event(by_id.get(row.get("event_id")))}
                 for row in current_items(events, project_root=root)]
        return ReviewResponse(project_path=str(root), mode=read_mode(root), suppressions=load_suppressions(root),
                              items=items, standing_approvals=load_project_approvals(root))
    except (SchemaError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(name="trace_update_project_preferences", title="Update project preferences",
          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
def trace_update_project_preferences(project_path: str, update: PreferenceUpdate) -> PreferenceReceipt:
    """Update Trace mode or item suppressions for a configured project."""
    try:
        root, _, _ = _configured_project(project_path)
        from .preferences import load_preferences, suppress, unsuppress, write_mode
        data = update.model_dump(exclude_none=True)
        if data.get("mode"):
            write_mode(root, data["mode"])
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
