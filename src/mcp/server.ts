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
import { listMemory, readMemory, writeMemory, prepareMemoryEdit, listSharedMemory, readSharedMemory, publishSharedMemory } from "../memory.js";
import {
  sessionId,
  activeSession,
  getSession,
  discoveryCoverage,
  previousSessions,
  historicalResource,
  linkHistoricalReassessment,
  noteResource,
  recordDecision,
  reportCompletion,
  finishSession,
  lastReviewedAt,
  readTaskActivity,
  recordMemoryAccess,
  recordPendingQuestion,
  pendingQuestions,
  recordPriorActivitySeen,
  unclosedTaskActivity,
  linkMemory,
  missingGuidance,
  memoryPrompt,
} from "../session.js";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { fingerprint } from "../trash.js";
import { configureProject, unconfigureProject } from "../setup.js";
import { ensureSharedOnboarding } from "../sharedOnboarding.js";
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
    process.env.CODEX_THREAD_ID || process.env.CURSOR_SESSION_ID || process.env.CLAUDE_CODE_SESSION_ID || process.env.CLAUDE_SESSION_ID || randomUUID(),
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
        "Use the uncamp-session-end skill when the user's objective is complete or they request analysis/cleanup of leftover project runtime resources (not source-code cleanup or refactoring). Review current resources and older project leftovers using current evidence; records and memory are discovery leads, never a complete inventory, current identity, or approval. Research lifecycle and consumers, and record exact identities only when they need a distinct decision, verification, approval, or reusable guidance; summarize routine homogeneous candidates. The agent performs native actions and verifies outcomes; MCP stores reported evidence. A cleanup request permits clear, evidence-backed reversible project actions. Leave shared, protected, unrelated, and uncertain resources untouched. A keep requires the user's explicit words asking to leave the resource after the task. Disk retirement requires exact-path approval, fresh fingerprint and protected-path/git checks, an immediate recheck, and the agent's native move to recoverable Trash; never permanently delete. Irreversible actions require approval for exact identities. On first-use setup, recommend specific actions and wait for the user's reply before acting. Use MCP tools for .uncamp state, not direct file reads. Status is read-only. Report checked scope and coverage gaps; closure is not proof of exhaustive discovery.",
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
    const sessionTools = new Set(["review_recorded_resources", "record_resource_identity", "record_resource_action", "record_pending_question", "link_resource_guidance", "link_historical_reassessment", "record_action_verification", "finish_project_review"]);
    if (sessionTools.has(name)) {
      const root = await configuredProject(a.project_path);
      const seed = taskId(a);
      const strict = a.session_id && (a.observation || ["record_resource_action", "record_pending_question", "link_resource_guidance", "link_historical_reassessment", "record_action_verification", "finish_project_review"].includes(name));
      if (!strict) {
        a = { ...a, session_id: await currentTask(root, seed) };
      }
    }
    const token = extra?._meta?.progressToken;
    const labels: Record<string, string> = {
      enable_project_tracking: "🏕️ Setting up project resource review",
      read_resource_guidance: "Reading resource guidance",
      review_recorded_resources: "Reviewing recorded resources",
      save_resource_guidance: "Saving resource guidance",
      finish_project_review: "Verifying project review completion",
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
    if (!error && name === "record_resource_identity" && typeof value?.session_id === "string")
      key = JSON.stringify([diagnosticRoot, value.session_id]);
    diagnostics.add(key, { name, arguments: requestArguments }, value);
    return { value, error, diagnostics: diagnostics.read(key) };
  }
  function tool(name: string, description: string, schema: any, handler: (a: any) => Promise<any>) {
    const titles: Record<string, string> = {
      enable_project_tracking: "🏕️ Enable project resource tracking",
      disable_project_tracking: "Disable project resource tracking",
      review_recorded_resources: "Review recorded project resources",
      protect_project_paths: "Update protected project paths",
      list_resource_guidance: "List resource guidance",
      read_resource_guidance: "Read resource guidance",
      save_resource_guidance: "Save resource guidance",
      record_resource_identity: "Record a project resource",
      record_resource_action: "Record a researched resource action",
      link_resource_guidance: "Link resource guidance",
      record_action_verification: "Record action verification",
      inspect_retirement_path: "Check a path before retirement",
      finish_project_review: "Verify project review completion",
    };
    server.registerTool(name, { title: titles[name] ?? name.replaceAll("_", " "), description, inputSchema: schema }, async (a: any, extra: any) => {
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
    "enable_project_tracking",
    "Configure this project for the current harness",
    { ...project, agent: z.enum(["codex", "claude", "cursor"]) },
    async (a) => {
      const root = await projectRoot(a.project_path);
      const first_use = !existsSync(path.join(root, ".uncamp", "preferences.json"));
      return {
        project_path: root,
        first_use,
        actions: await configureProject(a.project_path, [a.agent]),
      next: "🏕️ Review this project now. If first_use is true, treat this as first use even if .uncamp contains only published guidance: run uncamp-session-end even when records are empty. Consult relevant native harness memories where supported; if unavailable or not helpful, research project configuration, documentation, task context and scoped native inventories for persistent resources, active or dormant. Screen researched candidates for independent record-worthiness: record only when exact identity matters to a distinct lifecycle decision, verification, approval or reusable guidance; summarize routine/homogeneous candidates. Ordinary branch refs need individual records only when they carry distinct work, instructions, consumers, risk or a branch-specific action/approval. For candidates that warrant records, determine the best-supported action and evidence and show an inline table with a specific proposal for every row that warrants an independent record. Never write 'Your choice' or leave a proposal without a recommendation. The user can accept, correct or explicitly say to leave an item as it is. Wait for the user's response before acting on first-use proposals. Native memory is a discovery lead, not current identity or approval. On later cleanup requests, perform clear, evidence-backed reversible project actions without another confirmation; exact-path disk-retirement and exact-identity irreversible approvals still apply. Start a fresh agent session if newly installed tools/rules are not loaded; never claim this chat adopted them.",
      };
    },
  );
  tool("disable_project_tracking", "Remove project wiring; preserve memory and sessions", project, async (a) => ({
    actions: await unconfigureProject(a.project_path),
  }));
  tool("review_recorded_resources", "Read compact current_task state, pending questions and a bounded page of historical project records by default. Detailed task activity is opt-in. Historical records and questions are discovery hints; reassessed true/false indicates whether a later task linked a fresh review. History never establishes current identity or action approval. Set include_previous_sessions=false only when history is intentionally unnecessary", {
    ...session,
    include_previous_sessions: z.boolean().optional().describe("Defaults to true. Set false only for an intentionally current-task-only read."),
    include_task_activity: z.boolean().optional().describe("Defaults to false. Include detailed command/tool activity only when needed for reconciliation."),
    history_cursor: z.string().min(1).optional().describe("Continue the historical discovery page returned by the default or requested history read; restart if snapshot changed."),
    compact_history: z.boolean().optional().describe("Fold identical linked closed leave observations. Keep this option on every page. Omit for full history."),
    history_limit: z.number().int().min(1).max(100).optional(),
    historical_session_id: z.string().optional(),
    historical_resource_id: z.string().optional().describe("Together with historical_session_id, fetch one full historical record instead of status."),
  }, async (a) => {
    const root = await configuredProject(a.project_path), id = taskId(a);
    const detail = a.historical_session_id !== undefined || a.historical_resource_id !== undefined;
    if (detail) {
      if (!a.historical_session_id || !a.historical_resource_id || a.include_previous_sessions || a.history_cursor || a.history_limit || a.compact_history)
        throw new SchemaError("historical detail needs both IDs and no discovery options");
      return historicalResource(root, id, a.historical_session_id, a.historical_resource_id);
    }
    const includeHistory = a.include_previous_sessions !== false;
    if (!includeHistory && (a.history_cursor !== undefined || a.history_limit !== undefined || a.compact_history))
      throw new SchemaError("history options require include_previous_sessions");
    if (a.history_cursor !== undefined) {
      const { last_reviewed_at: _lr, acknowledged_activity: _ack, ...page } = await previousSessions(root, id, a.history_cursor, a.history_limit, a.compact_history);
      return { previous_sessions: page };
    }
    const saved = await getSession(root, id);
    const { prior_activity_seen: _seen, acknowledged_prior_activity: _ackSelf, ...visibleSaved } = saved;
    const activity = a.include_task_activity ? await readTaskActivity(root, id) : undefined;
    const historyResult = includeHistory ? await previousSessions(root, id, a.history_cursor, a.history_limit ?? 10, a.compact_history) : undefined;
    const lastReviewed = historyResult ? historyResult.last_reviewed_at : await lastReviewedAt(root);
    const prior = includeHistory && a.include_task_activity ? await unclosedTaskActivity(root, id, historyResult?.acknowledged_activity) : { sessions: [], seen: [] };
    if (prior.seen.length) await recordPriorActivitySeen(root, id, prior.seen);
    const { seen: _priorSeen, ...priorPublic } = prior;
    const previous = historyResult ? (({ last_reviewed_at: _lr, acknowledged_activity: _ack, ...rest }) => rest)(historyResult) : undefined;
    const enclosing = enclosingProject(root);
    return {
      project_path: root, uncamp_version: pkg.version, preferences: await loadPreferences(root),
      last_reviewed_at: lastReviewed,
      ...(enclosing ? { enclosing_project: enclosing, nesting: "Another configured uncamp project encloses this one. Record resources and guidance in the project that owns each resource; resolve ownership by passing the resource's path as project_path." } : {}),
      pending_questions: pendingQuestions(saved),
      current_task: { session_id: id, ...visibleSaved, discovery: discoveryCoverage(saved), ...(activity ? { task_activity: activity } : {}) },
      coverage: "Records are not a complete project inventory or live check; empty records do not prove cleanliness. last_reviewed_at is a scoped discovery hint, never proof older resources are unchanged. For project analysis/cleanup follow uncamp-session-end using native project memory/current evidence beyond records; report inaccessible sources. A status request authorizes no cleanup.",
      ...(previous ? { previous_sessions: previous } : {}),
      ...(priorPublic.sessions.length ? { prior_task_activity: priorPublic } : {}),
    };
  });
  tool(
    "link_historical_reassessment",
    "Link a newly recorded current-task resource to the earlier task resource it reassesses, including an interrupted task; the earlier receipt stays immutable and this link grants no action approval",
    { ...resource, historical_session_id: z.string(), historical_resource_id: z.string() },
    async (a) => linkHistoricalReassessment(await configuredProject(a.project_path), taskId(a), a.resource_id, a.historical_session_id, a.historical_resource_id),
  );
  tool(
    "protect_project_paths",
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
    "list_resource_guidance",
    "List resource notes and situation headings; read relevant notes before deciding, and before creating a note so guidance for the same resource goes into its existing note",
    project,
    async (a) => {
      const root = await configuredProject(a.project_path);
      const listed = await listMemory(root);
      listedCatalogue.set(JSON.stringify([root, await currentTask(root, taskId(a))]), catalogueHash(listed.notes));
      return { ...listed, shared: await listSharedMemory(root) };
    },
  );
  tool(
    "list_shared_guidance",
    "List deliberately published project guidance, including in a clone that has not enabled Uncamp",
    project,
    async (a) => listSharedMemory(await projectRoot(a.project_path)),
  );
  tool(
    "read_shared_guidance",
    "Read one published project note; it is guidance, never a current identity or approval",
    { ...project, name: z.string() },
    async (a) => readSharedMemory(await projectRoot(a.project_path), a.name),
  );
  tool(
    "publish_shared_guidance",
    "After showing the exact proposed Markdown and conditional onboarding instruction to the user and receiving approval, copy a reviewed local note into .uncamp/shared and add a conditional instruction for Codex, Claude Code and Cursor. This does not stage, commit or push. Never publish raw sessions, preferences, local paths, approvals or private details.",
    { ...project, name: z.string(), markdown: z.string(), source_hash: z.string().regex(/^[a-f0-9]{64}$/), expected_hash: z.string().regex(/^[a-f0-9]{64}$/).optional(), user_approval: z.string().trim().min(1) },
    async (a) => {
      const root = await configuredProject(a.project_path);
      const note = await publishSharedMemory(root, a.name, a.markdown, a.source_hash, a.expected_hash);
      const changed_onboarding_files = await ensureSharedOnboarding(root);
      const onboarding_files = ["AGENTS.md", "CLAUDE.md", ".cursor/rules/uncamp-shared.mdc"].map(file => path.join(root, file));
      return { ...note, onboarding_files, changed_onboarding_files };
    },
  );
  tool(
    "read_resource_guidance",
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
    "save_resource_guidance",
    "Create or update reusable handling guidance for a resource's chosen action or why it was left untouched. Record a decision for every resource_id before writing; linked resources are validated before any note changes. List the catalogue before creating; add situations to an existing note for the same resource. Omit expected_hash to create; pass the current read hash to revise. resource_ids links the written note to those decided resources in this task.",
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
        .describe("Omit for creation. For an update, use the exact hash returned by read_resource_guidance."),
      resource_ids: z.array(z.string()).optional().describe("Decided resources in this task whose handling this note now covers"),
    },
    async (a) => {
      const root = await configuredProject(a.project_path), task = await currentTask(root, taskId(a));
      const resourceIds = [...new Set<string>(a.resource_ids ?? [])];
      if (resourceIds.length) {
        const saved = await getSession(root, task);
        for (const id of resourceIds) {
          const row = saved.resources.find((resource) => resource.id === id);
          if (!row) throw new SchemaError(`resource ${id} is not recorded in this task`);
          if (!row.decision) throw new SchemaError(`record the decision first for resource ${id}`);
        }
      }
      if (a.expected_hash === undefined) {
        const listed = listedCatalogue.get(JSON.stringify([root, task]));
        if (listed !== catalogueHash((await listMemory(root)).notes))
          throw new SchemaError("list the memory catalogue in this task first (list_resource_guidance); if a note already covers this resource, add a situation to it instead of creating another");
      }
      const written = await writeMemory(root, a.name, a.markdown, a.expected_hash);
      await recordMemoryAccess(root, task, a.name, written.hash, true);
      listedCatalogue.set(JSON.stringify([root, task]), catalogueHash((await listMemory(root)).notes));
      const linked: string[] = [];
      for (const id of resourceIds) linked.push((await linkMemory(root, task, id, { memory_name: a.name })).id);
      return { ...written, ...(linked.length ? { linked_resources: linked } : {}) };
    },
  );
  tool(
    "record_resource_identity",
    "After researching and deciding that a candidate needs an independent lifecycle decision, record exactly one project resource identity per call, including persistent resources that are not currently running. Do not use this tool to mirror inventories: routine/homogeneous candidates should be summarized, and ordinary branch refs need individual records only when they have distinct work, instructions, consumers, risk or a branch-specific action/approval. For candidates that do need records, make a separate call per exact identity; never bundle several IDs, paths or resources into one row. Optionally link to exact resources already recorded in this task that this resource monitors, belongs to, or depends on.",
    {
      ...session,
      name: z.string().min(1),
      location: z.string().min(1).describe("The exact native identity or location of one resource, such as an absolute path, process identity, container/image ID, device UDID, cloud resource ID or URL. Include resources evidenced by the project even when currently stopped. If multiple resources can be addressed separately, make one call per resource; do not combine identities in this field."),
      observation: z.strictObject({
        basis: z.string().trim().min(1),
        verification_method: z.string().trim().min(1),
        evidence: z.string().trim().min(1),
        memory_name: z.string().min(1).optional(),
        no_guidance_reason: z.string().trim().min(1).optional(),
        historical_session_id: z.string().min(1).optional(),
        historical_resource_id: z.string().min(1).optional(),
      }).optional().describe("New identity only. Record verified leave-in-place evidence and optional historical link atomically. Never for actions, keeps, pending questions or uncertainty."),
      related_resource_ids: z.array(z.string().min(1)).optional().describe("Optional links to resources already recorded in this task that this resource monitors, belongs to, or depends on. These are resource IDs, not names or locations; each linked resource remains a separate record."),
    },
    async (a) => noteResource(await configuredProject(a.project_path), taskId(a), a),
  );
  tool(
    "record_resource_action",
    "Record the agent's chosen project-native lifecycle action in its own words. The action vocabulary is open-ended. Keep needs the user's explicit words; disk retirement and irreversible native actions need exact-target approval. Record a concise user_approval marker and the exact approved target in approved_path or approved_identity. Link reusable guidance with memory_name (a note read or written this task) or no_guidance_reason.",
    {
      ...resource,
      action: z.string().trim().min(1).describe("The chosen native action, in plain language: for example stop a task-only service, remove an approved container, restore a setup change, archive an artifact, or leave a shared resource untouched"),
      disposition: z.enum(["act", "keep", "leave"]).optional().describe("act performs the action; keep requires explicit user words asking to leave the resource after the task; leave records evidence for why this resource is intentionally unchanged"),
      basis: z.string().min(1),
      user_confirmation: z.string().optional().describe("Required for keep: the user's own words asking to leave this resource after the task (current instruction or quoted in the cited note). The task request to start, check or show it is not a keep."),
      disk_retirement: z.boolean().optional().describe("true when retiring a disk path; requires exact-path approval, an absolute approved_path, and the fingerprint from inspect_retirement_path. Use your own native move to a recoverable Trash. If no recoverable Trash exists or the move fails, leave the file in place, report it and ask; never fall back to permanent deletion (rm -rf)."),
      approved_path: z.string().optional().describe("The exact absolute path the user approved; must match this resource's location"),
      expected_fingerprint: z.string().optional().describe("The measured fingerprint returned by inspect_retirement_path; recheck it immediately before the agent's own native Trash move"),
      irreversible: z.boolean().optional().describe("true for a native action that cannot be undone or sent to Trash"),
      approved_identity: z.string().optional().describe("For an irreversible native action, the exact identity approved by the user; must match this resource's recorded location"),
      user_approval: z.string().optional().describe("A concise marker that the user approved this exact path or resource; the exact target is recorded separately"),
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
    "record_pending_question",
    "Record a user decision or blocker that a subagent cannot resolve. Pass the parent's current task session_id to route the question through shared task state; it does not decide, authorize, or verify any resource action. A pending question allows the rest of a reviewed task to close, while this resource remains waiting and must be freshly reassessed later.",
    { ...resource, question: z.string().trim().min(1), recommendation: z.string().trim().min(1), reason: z.string().trim().min(1) },
    async (a) => {
      const root = await configuredProject(a.project_path), row = await recordPendingQuestion(root, taskId(a), a.resource_id, a.question, a.recommendation, a.reason);
      return { resource_id: row.id, pending_question: row.pending_question, next: "Relay this concise question and recommendation to the user at the next natural pause. The recommendation is not approval; wait for the user's answer before acting." };
    },
  );
  tool(
    "link_resource_guidance",
    "Link a decided resource to the note holding reusable handling guidance (read or written this task), or give no_guidance_reason for a genuine one-off. Leaves the decision and verified result unchanged.",
    { ...resource, memory_name: z.string().optional(), no_guidance_reason: z.string().optional().describe("Only for a genuine one-off; anything the project or its tasks create again, including test fixtures, needs a note") },
    async (a) => {
      const row = await linkMemory(await configuredProject(a.project_path), taskId(a), a.resource_id, a);
      return { resource_id: row.id, decision: row.decision };
    },
  );
  tool(
    "record_action_verification",
    "Record how the agent verified the current resource state after its chosen native action, or describe an unresolved blocker. Pass resource_id, status, verification_method, and evidence. Use the native source that owns the state; an app/task label such as stopped is not proof that its process ended. For process trees or watchers, verify the exact live process/job identity and relevant children. For decisions based on worktree cleanliness, publication, or active use, include those facts in the evidence rather than only confirming the directory exists. For a handled disk retirement, provide retired_to after the agent uses its own native move to a recoverable Trash. uncamp confirms the original is gone and the destination exists. If no recoverable Trash exists or the move fails, leave the file in place, report it and ask; never fall back to permanent deletion (rm -rf).",
    { ...resource, status: z.enum(["handled", "unresolved"]).describe("Use unresolved when identity, live state, ownership, consumers, or lifecycle evidence is incomplete."), verification_method: z.string().trim().min(1).describe("Name the native source or command used to check the present state; do not rely only on a harness task-status label."), evidence: z.string().min(1).describe("State the observed result for the exact resource and the facts that support the decision, including relevant consumers/dependencies. Existence alone is insufficient when the decision relies on cleanliness, publication, activity, or process status."), retired_to: z.string().optional().describe("For a disk retirement: the absolute path where the agent's native Trash move put the item; code confirms the original is gone and this destination exists before the item counts as retired") },
    async (a) => {
      const root = await configuredProject(a.project_path), id = taskId(a);
      const row = await reportCompletion(root, id, a.resource_id, a.status, a.evidence, a.verification_method, a.retired_to);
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
    "inspect_retirement_path",
    "Measure an exact project path before deciding whether to retire it; also works for a memory note or its revision directory",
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
    "finish_project_review",
    "Close handled bookkeeping with an agent-reported discovery review; every decided resource needs a memory link or no_guidance_reason. Unresolved resources block closure unless that resource has a structured pending user question; waiting is never treated as handled or kept. Success explicitly returns status 'closed'; a tool error or refusal means the review remains pending. Closure never proves exhaustive discovery",
    { ...session, review: z.object({
      summary: z.string().trim().min(1).describe("Brief checked project scope and evidence beyond records, including task activity and related artifacts. No transcript."),
      candidates_reconciled: z.literal(true).describe("All concrete candidates identified during the review were noted and reconciled; unknown identities are reported in gaps. Never affirm while candidates are omitted."),
      gaps: z.array(z.string().trim().min(1)).describe("Unchecked sources, uncertain attribution/identity and incomplete coverage; empty only when no known gaps. Not a claim of exhaustive discovery."),
    }), memory_notes: z.array(z.string()).optional().describe("Resource note filenames holding reusable guidance about reviewed resources not noted or acted on (for example, postgres.md). Use filenames, not headings or resource descriptions; the note must already exist." ) },
    async (a) => finishSession(await configuredProject(a.project_path), taskId(a), a.review, a.memory_notes),
  );
  return server;
}
export async function startServer() {
  await createServer().connect(new StdioServerTransport());
}
