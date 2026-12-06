import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { readFile, realpath } from "node:fs/promises";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { configuredProject, projectRoot } from "../projectRoot.js";
import { isProjectUncampDir } from "../projectRoot.js";
import { loadPreferences, writePreferences } from "../preferences.js";
import { listMemory, readMemory, writeMemory, withMemoryLock, prepareMemoryEdit } from "../memory.js";
import {
  sessionId,
  activeSession,
  getSession,
  discoveryCoverage,
  previousSessions,
  historicalResource,
  noteResource,
  recordDecision,
  reportCompletion,
  finishSession,
  stopNoted,
  recordTrashResult,
  recordMemoryAccess,
  linkMemory,
  missingGuidance,
  memoryPrompt,
} from "../session.js";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { fingerprint, moveToTrash } from "../trash.js";
import { configureProject, unconfigureProject } from "../setup.js";
import { SchemaError } from "../core.js";

import { TextDiagnostics } from "../presentation.js";

const pkg = JSON.parse(await readFile(new URL("../../package.json", import.meta.url), "utf8"));
const project = { project_path: z.string(), session_id: z.string().optional() };
const session = { ...project, session_id: z.string().optional() };
const resource = { ...session, resource_id: z.string() };

/** State is shared across linked worktrees; file actions stay in the selected checkout. */
async function actionRoot(input: string) {
  const start = await realpath(input);
  try {
    return await realpath(
      execFileSync("git", ["-C", start, "rev-parse", "--show-toplevel"], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      }).trim(),
    );
  } catch {
    return projectRoot(input);
  }
}
async function actionTarget(input: string, requested: string, stateRoot: string) {
  let base = await actionRoot(input);
  const memory = path.join(stateRoot, ".uncamp", "memory");
  const sharedRelative =
    !path.isAbsolute(requested) && (requested === ".uncamp/memory" || requested.startsWith(".uncamp/memory/"));
  const target = path.resolve(sharedRelative ? stateRoot : base, requested);
  if (target === memory || target.startsWith(memory + path.sep)) base = stateRoot;
  if (!target.startsWith(base + path.sep)) throw new SchemaError("outside-selected-project");
  return { base, target };
}
export function createServer() {
  const connectionSession = sessionId(
    process.env.CODEX_THREAD_ID || process.env.CURSOR_SESSION_ID || process.env.CLAUDE_SESSION_ID || randomUUID(),
  );
  const activeTasks = new Map<string, string>();
  async function currentTask(root: string, seed: string) {
    const key = JSON.stringify([root, seed]);
    const id = await activeSession(root, activeTasks.get(key) ?? seed);
    activeTasks.set(key, id);
    return id;
  }
  const taskId = (a: { session_id?: string }) => sessionId(a.session_id ?? connectionSession);
  const server = new McpServer(
    { name: "uncamp", version: pkg.version },
    {
      instructions:
        "The agent identifies resources and chooses native lifecycle actions. The project resource tools store plain Markdown guidance and task state, verify noted process identities, and move explicitly approved exact paths to Trash. When a user asks to install the tools for a project or requests project analysis/cleanup, check whether the project has a .uncamp directory. If absent, treat it as first use: consult relevant native harness memories where available, research current project resources, show candidates with evidence and proposed actions in an inline table, and wait for the user's choices before acting. This does not waive exact-path or irreversible-action approvals. At task completion or explicit project analysis/cleanup, follow uncamp-session-end to review current and older project leftovers using project-relevant native harness memory and current evidence, including resources absent from records. Records are not a complete inventory or proof of cleanliness; status requests authorize no cleanup. Reconcile candidates seen during task activity, follow related outputs beyond examples, and note exact identities before further research. Task state holds this resource's decision and verified outcome; resource memory holds reusable handling guidance for future tasks. Link every decided resource to its note, written or read and verified this task, or give a no_guidance_reason; resources you review and keep because a note says so are noted and decided too. Resources evidence shows are active for other work or owned by another project or checkout are left unnoted and named in the review; an idle leftover from this project is a candidate whoever started it, and uncertain candidates are noted as unresolved. Use these tools, never direct reads of .uncamp files. A keep needs the user's words asking to leave the resource after the task; a request to start, check or show it is not one. Deleting images, containers, volumes, build records, caches or simulator devices is irreversible even when created this task: record irreversible with the user's approval words. Finish with checked scope and coverage gaps; closed bookkeeping is not exhaustive discovery. Read relevant memory before deciding. Memory never grants retirement approval.",
    },
  );
  const diagnostics = new TextDiagnostics();
  // Per-connection catalogue snapshots: a new note is created only after listing the current catalogue.
  const listedCatalogue = new Map<string, string>();
  const catalogueHash = (notes: unknown) => createHash("sha256").update(JSON.stringify(notes)).digest("hex");
  /** A configured project enclosing this one: its guidance is not visible here, and resources may belong to either. */
  function enclosingProject(root: string) {
    for (let cur = path.dirname(root); cur !== path.dirname(cur); cur = path.dirname(cur))
      if (isProjectUncampDir(cur) && existsSync(path.join(cur, ".uncamp", "preferences.json"))) return cur;
    return undefined;
  }
  async function invoke(name: string, a: any, handler: (a: any) => Promise<any>, extra?: any) {
    const requestArguments = a;
    const sessionTools = new Set(["uncamp_get_status", "uncamp_note_resource", "uncamp_record_decision", "uncamp_link_memory", "uncamp_report_completion", "uncamp_stop_workload", "uncamp_move_to_trash", "uncamp_finish_session"]);
    if (sessionTools.has(name)) {
      const root = await configuredProject(a.project_path);
      const seed = taskId(a);
      const strict = a.session_id && (["uncamp_record_decision", "uncamp_link_memory", "uncamp_report_completion", "uncamp_stop_workload", "uncamp_finish_session"].includes(name) || (name === "uncamp_move_to_trash" && a.resource_id));
      if (!strict) {
        a = { ...a, session_id: await currentTask(root, seed) };
      }
    }
    const token = extra?._meta?.progressToken;
    const labels: Record<string, string> = {
      uncamp_read_memory: "Reading resource guidance",
      uncamp_get_status: "Reviewing recorded resources",
      uncamp_write_memory: "Saving resource guidance",
      uncamp_stop_workload: "Checking workload identity before a stop request",
      uncamp_move_to_trash: "Checking the exact-path Trash request",
      uncamp_finish_session: "Verifying cleanup completion",
    };
    const label = labels[name];
    const progress = async (step: number, message: string) => {
      if (token !== undefined && label) {
        // UI delivery must never change action authorization or its verified result.
        try { await extra.sendNotification({ method: "notifications/progress", params: { progressToken: token, progress: step, total: 1, message } }); }
        catch { /* A client may disconnect or decline progress rendering. */ }
      }
    };
    await progress(0, "🏕️ " + label + ".");
    const diagnosticRoot = await projectRoot(a.project_path);
    const diagnosticId = sessionTools.has(name) ? taskId(a) : await currentTask(diagnosticRoot, taskId(a));
    let key = JSON.stringify([diagnosticRoot, diagnosticId]);
    let value, error = false;
    try { value = await handler(a); }
    catch (e) { value = e instanceof Error ? e.message : String(e); error = true; }
    await progress(1, error ? "Request blocked; see the reported reason." : "Request completed; see the verified outcome.");
    if (!error && ["uncamp_note_resource", "uncamp_move_to_trash"].includes(name) && typeof value?.session_id === "string")
      key = JSON.stringify([diagnosticRoot, value.session_id]);
    diagnostics.add(key, { name, arguments: requestArguments }, value);
    return { value, error, diagnostics: diagnostics.read(key) };
  }
  function tool(name: string, description: string, schema: any, handler: (a: any) => Promise<any>) {
    const titles: Record<string, string> = {
      uncamp_setup_project: "Enable project resource tracking",
      uncamp_remove_project: "Disable project resource tracking",
      uncamp_get_status: "Review recorded project resources",
      uncamp_set_protected_paths: "Update protected project paths",
      uncamp_list_memory: "List resource guidance",
      uncamp_read_memory: "Read resource guidance",
      uncamp_write_memory: "Save resource guidance",
      uncamp_note_resource: "Record a project resource",
      uncamp_record_decision: "Choose a resource action",
      uncamp_link_memory: "Link resource guidance",
      uncamp_report_completion: "Record action verification",
      uncamp_stop_workload: "Stop the verified workload",
      uncamp_inspect_path: "Check a path before retirement",
      uncamp_move_to_trash: "Move the approved path to Trash",
      uncamp_finish_session: "Verify project review completion",
    };
    server.registerTool(name, { title: titles[name] ?? name.replace("uncamp_", "").replaceAll("_", " "), description, inputSchema: schema }, async (a: any, extra: any) => {
      try {
        const result = await invoke(name, a, handler, extra);
        const value = !result.error ? { ...result.value, diagnostics: result.diagnostics } : result.value;
        return { ...(result.error ? { isError: true } : {}), content: [{ type: "text" as const, text: typeof value === "string" ? value : JSON.stringify(value) }] };
      } catch (e) {
        return { isError: true, content: [{ type: "text" as const, text: e instanceof Error ? e.message : String(e) }] };
      }
    });
  }
  tool(
    "uncamp_setup_project",
    "Configure this project for the current harness",
    { ...project, agent: z.enum(["codex", "claude", "cursor"]) },
    async (a) => {
      return {
        project_path: await projectRoot(a.project_path),
        actions: await configureProject(a.project_path, [a.agent]),
        next: "Run an initial assessment with uncamp-session-end even when records are empty. Consult project-relevant native harness memories through supported retrieval or supplied context, then identify current resources from project evidence, research consumers/lifecycle and propose decisions. Native memory is a lead, not current identity or cleanup approval. If unavailable, use project evidence and report the gap. Setup authorizes no cleanup. Start a fresh agent session if newly installed tools/rules are not loaded; never claim this chat adopted them.",
      };
    },
  );
  tool("uncamp_remove_project", "Remove project wiring; preserve memory and sessions", project, async (a) => ({
    actions: await unconfigureProject(a.project_path),
  }));
  tool("uncamp_get_status", "Read current task resources and protections; include_previous_sessions exposes historical project resources as discovery hints, never current identity or action approval", {
    ...session,
    include_previous_sessions: z.boolean().optional(),
    history_cursor: z.string().min(1).optional().describe("Continue historical discovery; restart if snapshot changed."),
    history_limit: z.number().int().min(1).max(100).optional(),
    historical_session_id: z.string().optional(),
    historical_resource_id: z.string().optional().describe("Together with historical_session_id, fetch one full historical record instead of status."),
  }, async (a) => {
    const root = await configuredProject(a.project_path), id = taskId(a);
    const detail = a.historical_session_id !== undefined || a.historical_resource_id !== undefined;
    if (detail) {
      if (!a.historical_session_id || !a.historical_resource_id || a.include_previous_sessions || a.history_cursor || a.history_limit)
        throw new SchemaError("historical detail needs both IDs and no discovery options");
      return historicalResource(root, id, a.historical_session_id, a.historical_resource_id);
    }
    if (!a.include_previous_sessions && (a.history_cursor !== undefined || a.history_limit !== undefined))
      throw new SchemaError("history options require include_previous_sessions");
    if (a.history_cursor !== undefined)
      return { previous_sessions: await previousSessions(root, id, a.history_cursor, a.history_limit) };
    const saved = await getSession(root, id);
    const enclosing = enclosingProject(root);
    return {
      project_path: root, uncamp_version: pkg.version, preferences: await loadPreferences(root), session_id: id,
      ...(enclosing ? { enclosing_project: enclosing, nesting: "Another configured uncamp project encloses this one. Record resources and guidance in the project that owns each resource; resolve ownership by passing the resource's path as project_path." } : {}),
      ...saved, discovery: discoveryCoverage(saved),
      coverage: "Records are not a complete project inventory or live check; empty records do not prove cleanliness. For project analysis/cleanup follow uncamp-session-end using native project memory/current evidence beyond records; report inaccessible sources. A status request authorizes no cleanup.",
      ...(a.include_previous_sessions ? { previous_sessions: await previousSessions(root, id, a.history_cursor, a.history_limit) } : {}),
    };
  });
  tool(
    "uncamp_set_protected_paths",
    "Replace the project's additional protected paths, only on user instruction",
    { ...project, paths: z.array(z.string()), user_instruction: z.string().min(1) },
    async (a) => {
      const root = await configuredProject(a.project_path);
      const paths = [...new Set<string>(a.paths.map((p: string) => path.resolve(root, p)))];
      await writePreferences(root, { suppressedItems: paths.map((location) => ({ location })) });
      return { protected_paths: paths };
    },
  );
  tool(
    "uncamp_list_memory",
    "List resource notes and situation headings; read relevant notes before deciding, and before creating a note so guidance for the same resource goes into its existing note",
    project,
    async (a) => {
      const root = await configuredProject(a.project_path);
      const listed = await listMemory(root);
      listedCatalogue.set(JSON.stringify([root, await currentTask(root, taskId(a))]), catalogueHash(listed.notes));
      return listed;
    },
  );
  tool(
    "uncamp_read_memory",
    "Read resource Markdown, path and hash; revision history is opt-in",
    { ...project, name: z.string(), revision_hash: z.string().optional(), include_revisions: z.boolean().optional(), for_edit: z.boolean().optional().describe("Preserve a baseline and return the canonical path for the coding agent's internal editor; cannot edit historical revisions.") },
    async (a) => {
      const root = await configuredProject(a.project_path);
      if (a.for_edit && a.revision_hash) throw new SchemaError("historical revisions are read-only; open the current note for editing");
      if (!a.for_edit) {
        const note = await readMemory(root, a.name, a.revision_hash, a.include_revisions);
        if (!a.revision_hash) await recordMemoryAccess(root, await currentTask(root, taskId(a)), a.name, note.hash);
        return note;
      }
      const prepared = await prepareMemoryEdit(root, a.name, a.include_revisions);
      await recordMemoryAccess(root, await currentTask(root, taskId(a)), a.name, prepared.hash);
      return { ...prepared, next: "Use the internal file/artifact editor; include the absolute file link. No external editor. Agent saves require the current hash." };
    },
  );
  tool(
    "uncamp_write_memory",
    "Create or update a resource's reusable handling guidance (any outcome: keep, stop, remove, other handling). List the catalogue before creating; add situations to an existing note for the same resource. Omit expected_hash to create; pass the current read hash to revise. resource_ids links the written note to those decided resources in this task.",
    {
      ...project,
      name: z
        .string()
        .describe("Resource filename such as postgres.md; lowercase letters, numbers and hyphens, ending in .md"),
      markdown: z
        .string()
        .describe(
          "Plain Markdown with # Resource title, then ## Situation heading and recommendation prose. Use actual newlines. No frontmatter. Guidance about the resource, not about uncamp or the agent's tools. For values that change (IDs, sizes, dates, ports, counts), say how to find them, not this task's values.",
        ),
      expected_hash: z
        .string()
        .regex(/^[a-f0-9]{64}$/)
        .optional()
        .describe("Omit for creation. For an update, use the exact hash returned by uncamp_read_memory."),
      resource_ids: z.array(z.string()).optional().describe("Decided resources in this task whose handling this note now covers"),
    },
    async (a) => {
      const root = await configuredProject(a.project_path), task = await currentTask(root, taskId(a));
      if (a.expected_hash === undefined) {
        const listed = listedCatalogue.get(JSON.stringify([root, task]));
        if (listed !== catalogueHash((await listMemory(root)).notes))
          throw new SchemaError("list the memory catalogue in this task first (uncamp_list_memory); if a note already covers this resource, add a situation to it instead of creating another");
      }
      const written = await writeMemory(root, a.name, a.markdown, a.expected_hash);
      await recordMemoryAccess(root, task, a.name, written.hash, true);
      listedCatalogue.set(JSON.stringify([root, task]), catalogueHash((await listMemory(root)).notes));
      const linked: string[] = [];
      for (const id of a.resource_ids ?? []) linked.push((await linkMemory(root, task, id, { memory_name: a.name })).id);
      return { ...written, ...(linked.length ? { linked_resources: linked } : {}) };
    },
  );
  tool(
    "uncamp_note_resource",
    "Note exact current resource identity; continue work. Decide at task end unless task or safety needs it earlier.",
    {
      ...session,
      name: z.string().min(1),
      location: z.string().optional().describe("One exact native identity (an image or container ID, a device UDID, an absolute path or a URL). Note each separately; never combine several in one resource or note a group and its parts both"),
      pid: z.number().int().positive().optional().describe("Exact current PID established from task creation or project research; takes precedence over port"),
      port: z
        .number()
        .int()
        .min(1)
        .max(65535)
        .optional()
        .describe("Resolve the unique listener only when pid is omitted"),
    },
    async (a) => noteResource(await configuredProject(a.project_path), taskId(a), a),
  );
  tool(
    "uncamp_record_decision",
    "Record or revise this resource's task decision. Keep needs the user's explicit words; an irreversible native action needs the user's approval. Link reusable guidance with memory_name (a note read or written this task) or no_guidance_reason; linking later keeps the verified result.",
    {
      ...resource,
      action: z.enum(["stop", "keep", "handle"]),
      basis: z.string().min(1),
      user_confirmation: z.string().optional().describe("Required for keep: the user's own words asking to leave this resource after the task (current instruction or quoted in the cited note). The task request to start, check or show it is not a keep."),
      irreversible: z.boolean().optional().describe("true for a native action that cannot be undone or sent to Trash: deleting images, containers, volumes, build records, caches or simulator devices, even ones created in this task"),
      user_approval: z.string().optional().describe("The user's words approving the irreversible action and its exact identities"),
      memory_name: z.string().optional().describe("Resource note holding reusable handling guidance, read or written in this task"),
      no_guidance_reason: z.string().optional().describe("Why handling this resource yields no reusable guidance. Only for a genuine one-off; anything the project or its tasks build, start or create again (images, builds, servers, devices, caches, generated output), including test fixtures, needs a note instead"),
    },
    async (a) => {
      const row = await recordDecision(
        await configuredProject(a.project_path),
        taskId(a),
        a.resource_id,
        a,
        a.memory_name,
      );
      return {
        resource_id: row.id,
        decision: row.decision,
        ...(row.result ? { result: row.result } : {}),
      };
    },
  );
  tool(
    "uncamp_link_memory",
    "Link a decided resource to the note holding reusable handling guidance (read or written this task), or give no_guidance_reason for a genuine one-off. Leaves the decision and verified result unchanged.",
    { ...resource, memory_name: z.string().optional(), no_guidance_reason: z.string().optional().describe("Only for a genuine one-off; anything the project or its tasks create again, including test fixtures, needs a note") },
    async (a) => {
      const row = await linkMemory(await configuredProject(a.project_path), taskId(a), a.resource_id, a);
      return { resource_id: row.id, decision: row.decision };
    },
  );
  tool(
    "uncamp_report_completion",
    "Report verification of a native action or an unresolved blocker. Unresolved needs no decision; handled requires one. uncamp rechecks noted process state.",
    { ...resource, status: z.enum(["handled", "unresolved"]), evidence: z.string().min(1) },
    async (a) => {
      const root = await configuredProject(a.project_path), id = taskId(a);
      const row = await reportCompletion(root, id, a.resource_id, a.status, a.evidence);
      const saved = await getSession(root, id);
      const ready = saved.resources.every((r) => r.result?.status === "handled");
      return {
        resource_id: row.id,
        result: row.result,
        ...(ready ? { next: memoryPrompt(missingGuidance(saved)) } : {}),
      };
    },
  );
  tool(
    "uncamp_stop_workload",
    "Stop an explicitly stop-decided process after identity checks; record the verified result automatically",
    { ...resource, grace_seconds: z.number().min(0).max(30).default(5) },
    async (a) => {
      const row = await stopNoted(await configuredProject(a.project_path), taskId(a), a.resource_id, a.grace_seconds);
      return {
        resource_id: row.id,
        result: row.result,
      };
    },
  );
  tool(
    "uncamp_inspect_path",
    "Measure an exact project path before requesting retirement approval; also works for a memory note or its revision directory",
    { ...project, path: z.string() },
    async (a) => {
      const root = await configuredProject(a.project_path),
        { target } = await actionTarget(a.project_path, a.path, root);
      return {
        path: target,
        fingerprint: await fingerprint(target),
        ...(target.startsWith(path.join(root, ".uncamp", "memory") + path.sep) && target.endsWith(".md")
          ? { revisions_path: path.join(root, ".uncamp", "memory", ".history", path.basename(target)) }
          : {}),
      };
    },
  );
  tool(
    "uncamp_move_to_trash",
    "Move this exact approved path with its expected fingerprint to Trash; record the result automatically. Also forgets exact memory paths.",
    {
      ...session,
      path: z.string(),
      expected_fingerprint: z.string(),
      user_approval: z.string().min(1),
      resource_id: z.string().optional(),
    },
    async (a) => {
      if (!a.user_approval.trim()) throw new SchemaError("explicit user approval for the exact path is required");
      const root = await configuredProject(a.project_path),
        { base, target } = await actionTarget(a.project_path, a.path, root),
        relative = path.relative(base, target);
      let id = taskId(a);
      if (!target.startsWith(base + path.sep)) throw new SchemaError("outside-selected-project");
      const current = await getSession(root, id);
      let standalone = !a.resource_id && (!!current.ended_at || current.resources.length === 0);
      let row;
      if (a.resource_id) {
        if (current.ended_at)
          throw new SchemaError("session is closed; note the resource in the current task before acting");
        row = current.resources.find((r) => r.id === a.resource_id);
        if (!row || row.process || path.resolve(base, row.location) !== target)
          throw new SchemaError("resource must identify this exact non-process path");
      } else {
        const noted = await noteResource(root, id, { name: path.basename(target), location: target });
        if (noted.session_id !== id) standalone = true;
        id = noted.session_id;
        row = noted.resource;
      }
      if (row.decision?.action === "keep")
        throw new SchemaError("resource explicitly kept; reconcile the user's changed instruction and revise its decision before retirement");
      if (row.decision && row.decision.action !== "handle")
        throw new SchemaError("resource has an incompatible decision; reconcile it before retirement");
      if (!row.decision) await recordDecision(root, id, row.id, {
        action: "handle", basis: "Exact Trash action approved by the user: " + a.user_approval,
      });
      const move = () =>
        moveToTrash(base, relative, a.expected_fingerprint, {
          consent: [relative],
          allowMemory: true,
          stateRoot: root,
        });
      const destination =
        target === path.join(root, ".uncamp", "memory") ||
        target.startsWith(path.join(root, ".uncamp", "memory") + path.sep)
          ? await withMemoryLock(root, move)
          : await move();
      await recordTrashResult(root, id, row.id, destination);
      let closed;
      if (standalone) {
        try { closed = await finishSession(root, id); }
        catch (e) {
          // A concurrent resource may have joined this task. Preserve the verified receipt.
          if (!(e instanceof SchemaError && e.message.startsWith("Session not closed:"))) throw e;
        }
      }
      const sessionClosed = closed?.status === "closed";
      return {
        session_id: id,
        resource_id: row.id,
        path: target,
        trash_destination: destination,
        status: "moved_to_trash",
        session_closed: sessionClosed,
        discovery: "not_reported",
        ...(closed?.next_session_id ? { next_session_id: closed.next_session_id } : {}),
        next: "Trash receipt verified; discovery not reported. Follow session-end for the project review, reconcile candidates, report coverage gaps and remember reusable handling guidance; bookkeeping closure is not a clean-project result.",
      };
    },
  );
  tool(
    "uncamp_finish_session",
    "Close handled bookkeeping with an agent-reported discovery review; every decided resource needs a memory link or no_guidance_reason; unresolved resources block closure. Closure never proves exhaustive discovery",
    { ...session, review: z.object({
      summary: z.string().trim().min(1).describe("Brief checked project scope and evidence beyond records, including task activity and related artifacts. No transcript."),
      candidates_reconciled: z.literal(true).describe("All concrete candidates identified during the review were noted and reconciled; unknown identities are reported in gaps. Never affirm while candidates are omitted."),
      gaps: z.array(z.string().trim().min(1)).describe("Unchecked sources, uncertain attribution/identity and incomplete coverage; empty only when no known gaps. Not a claim of exhaustive discovery."),
    }), memory_notes: z.array(z.string()).optional().describe("Notes holding reusable guidance about reviewed resources that were not noted or acted on, such as shared resources left untouched") },
    async (a) => finishSession(await configuredProject(a.project_path), taskId(a), a.review, a.memory_notes),
  );
  return server;
}
export async function startServer() {
  await createServer().connect(new StdioServerTransport());
}
