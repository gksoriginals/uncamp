import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { readFile, mkdir, writeFile, access, readdir } from "node:fs/promises";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { configuredProject, defaultIndexPath, loadIndex, upsertProject } from "../projectRoot.js";
import { loadPreferences, writePreferences, readMode, suppress } from "../preferences.js";
import { currentItems, readEvents, writeEventsMarkdown } from "../memory.js";
import {
  getProjectGuidance,
  recordProjectGuidance,
  recordProjectOutcome,
  recordResourceDecision,
  savedMemoryForPid,
} from "../guidance.js";
import { listMemory, viewMemory, editMemory, deleteMemory } from "../memoryTools.js";
import { getSession, noteWorkload, finishSession, stopNoted } from "../session.js";
import { fingerprint, moveToTrash } from "../trash.js";
import { listeningPid } from "../workloads.js";
import { SchemaError } from "../core.js";
import { configureProject, unconfigureProject } from "../setup.js";

const server = new McpServer(
  { name: "uncamp", version: "0.1.0" },
  {
    instructions:
      "uncamp provides project setup, per-project memory, workload notes, preferences, and two mechanics: stopping a noted workload after an identity check, and moving an approved path to Trash after safety checks. The agent makes every decision; uncamp never decides what to keep or stop.",
  },
);
const obj = z.record(z.string(), z.any());
const result = (data: any) => ({
  content: [{ type: "text" as const, text: JSON.stringify(data) }],
  structuredContent: data,
});
function tool(name: string, description: string, schema: any, handler: (a: any) => Promise<any>) {
  server.registerTool(name, { description, inputSchema: schema }, async (a: any) => result(await handler(a)));
}
const project = { project_path: z.string() };
tool("uncamp_get_project_status", "Read configured project status and current memory items", project, async (a) => {
  const { root, entry, memory } = await configuredProject(a.project_path),
    prefs = await loadPreferences(root);
  return {
    project_id: entry.id,
    project_path: root,
    mode: prefs.mode,
    preferences: prefs,
    items: await currentItems(await readEvents(memory), root),
  };
});
tool(
  "uncamp_get_session_status",
  "Read session state and noted workloads",
  { ...project, session_id: z.string().optional() },
  async (a) => {
    const { root } = await configuredProject(a.project_path),
      s = await getSession(root, a.session_id);
    return {
      project_path: root,
      session_id: s.session_id,
      session: s.session,
      workloads: s.workloads,
      still_running: [],
      reminder: "",
    };
  },
);
tool(
  "uncamp_note_workload",
  "Note a resource that continues running after its command",
  {
    ...project,
    pid: z.number().optional(),
    port: z.number().optional(),
    session_id: z.string().optional(),
    kind: z.string().default("process"),
    reason: z.string().default(""),
  },
  async (a) => {
    const { root } = await configuredProject(a.project_path);
    const pid = a.pid ?? listeningPid(a.port);
    const r = await noteWorkload(root, { ...a, pid });
    const saved = await savedMemoryForPid(root, pid, r.session_id);
    return {
      ok: true,
      session_id: r.session_id,
      count: r.workloads.length,
      workloads: r.workloads,
      pid,
      saved_memory: saved,
      detail: saved
        .slice(0, 2)
        .map((x) => x.message)
        .join(" "),
    };
  },
);
tool(
  "uncamp_record_resource_decision",
  "Record the end-of-task decision for a noted workload",
  {
    ...project,
    pid: z.number(),
    decision: z.enum(["stop", "keep"]),
    resource: z.string().optional(),
    reason: z.string().optional(),
    sources: z.array(z.string()).optional(),
    memory_event_id: z.string().optional(),
    agent: z.string().default("unknown"),
    session_id: z.string().optional(),
  },
  recordResourceDecision,
);
tool(
  "uncamp_finish_session",
  "Close a session record without stopping workloads",
  { ...project, session_id: z.string().optional() },
  async (a) => {
    const { root } = await configuredProject(a.project_path),
      r = await finishSession(root, a.session_id),
      workloads = r.session?.workloads ?? [],
      still_running = workloads.filter((x: any) => x.running).map((x: any) => x.pid),
      unkept = workloads.filter((x: any) => x.running && x.decision?.outcome !== "keep").map((x: any) => x.pid);
    return {
      project_path: root,
      session_id: r.session_id,
      session: r.session,
      workloads,
      still_running,
      reminder: unkept.length
        ? `Still running although the decision is stop: ${unkept.join(", ")}. Stop them with uncamp_stop_workload before your final answer.`
        : "",
    };
  },
);
tool(
  "uncamp_stop_workload",
  "Stop a noted workload after rechecking identity",
  { ...project, pid: z.number(), session_id: z.string().optional(), grace_seconds: z.number().default(5) },
  async (a) => {
    const { root } = await configuredProject(a.project_path);
    return stopNoted(root, a.pid, a.session_id, a.grace_seconds);
  },
);
tool(
  "uncamp_move_to_trash",
  "Move an approved exact project path to Trash",
  { ...project, path: z.string(), user_approval: z.string().default(""), expected_fingerprint: z.string().optional() },
  async (a) => {
    const { root } = await configuredProject(a.project_path),
      raw = path.resolve(root, a.path);
    if (!raw.startsWith(root + path.sep)) throw new SchemaError(`outside-selected-project: ${a.path}`);
    if (!(await readMode(root))) throw new Error("preferences unavailable");
    const fp = await fingerprint(raw);
    if (a.expected_fingerprint && fp !== a.expected_fingerprint)
      throw new SchemaError(`fingerprint-mismatch: ${path.relative(root, raw)}`);
    if ((await readMode(root)) === "record_only")
      return {
        status: "would_retire",
        path: raw,
        fingerprint: fp,
        detail: "record_only project: nothing moved. Report this as Would retire.",
      };
    if (!a.user_approval.trim())
      throw new SchemaError(
        "explicit user approval for this exact path is required (pass the user's words as user_approval)",
      );
    const dest = await moveToTrash(root, path.relative(root, raw), fp);
    return {
      status: "moved_to_trash",
      path: raw,
      trash_destination: dest,
      fingerprint: fp,
      detail: "Moved to the Trash. Record it with uncamp_record_verified_outcome (outcome moved, trash_destination).",
    };
  },
);
tool("uncamp_get_project_preferences", "Read uncamp project preferences", project, async (a) => {
  const { root } = await configuredProject(a.project_path);
  return { ok: true, preferences: await loadPreferences(root) };
});
tool(
  "uncamp_update_project_preferences",
  "Update project mode or suppressions",
  { ...project, update: obj },
  async (a) => {
    const { root } = await configuredProject(a.project_path),
      u = a.update;
    if (!Object.keys(u).length) throw new SchemaError("provide at least one preference change");
    if (u.mode) await writePreferences(root, { mode: u.mode });
    if (u.suppress_location) await suppress(root, { location: u.suppress_location, whatId: u.suppress_item_id });
    return { ok: true, preferences: await loadPreferences(root) };
  },
);
tool("uncamp_review_project", "Review project records", { ...project }, async (a) => {
  const { root, memory } = await configuredProject(a.project_path);
  return {
    project_path: root,
    mode: await readMode(root),
    suppressions: (await loadPreferences(root)).suppressed_items,
    items: await currentItems(await readEvents(memory), root),
    standing_approvals: [],
  };
});
tool(
  "uncamp_get_project_guidance",
  "Read current project guidance",
  { ...project, item_ids: z.array(z.string()).optional(), location_prefix: z.string().optional() },
  (a) => getProjectGuidance(a.project_path, a.item_ids, a.location_prefix),
);
tool(
  "uncamp_record_project_guidance",
  "Record or revise scoped project guidance",
  {
    ...project,
    item: obj,
    recommendations: z.array(obj),
    claim: z.enum(["observed", "inferred", "verified"]),
    agent: z.string(),
    session_id: z.string(),
    base_event_id: z.string().optional(),
  },
  recordProjectGuidance,
);
tool(
  "uncamp_record_verified_outcome",
  "Record an action already completed",
  {
    ...project,
    session_id: z.string(),
    agent: z.string(),
    item: obj,
    outcome: z.string(),
    summary: z.string(),
    evidence: z.array(z.string()),
    can_go_when: z.string().optional(),
    workload_pid: z.number().optional(),
    trash_destination: z.string().optional(),
    tool: z.string().optional(),
    operation_id: z.string().optional(),
  },
  recordProjectOutcome,
);
tool(
  "uncamp_setup_project",
  "Configure project rules and registration",
  { ...project, agent: z.enum(["codex", "claude", "cursor"]), mode: z.enum(["local", "standard"]).default("local") },
  async (a) => {
    const root = path.resolve(a.project_path);
    await configureProject(root, [a.agent], a.mode);
    await upsertProject(defaultIndexPath(), {
      project_id: path.basename(root),
      memory_dir: path.join(root, ".uncamp", "memory"),
      roots: [root],
    });
    return { ok: true, project_path: root, status: "configured", actions: [`configured ${a.agent}`] };
  },
);
tool("uncamp_remove_project", "Remove project wiring and registration", { ...project }, async (a) => {
  const { root } = await configuredProject(a.project_path);
  await unconfigureProject(root);
  return {
    ok: true,
    project_path: root,
    status: "removed",
    actions: ["removed project wiring"],
    retained_records: [path.join(root, ".uncamp/memory"), path.join(root, ".uncamp/sessions")],
  };
});
tool("uncamp_clear_project_memory", "Move project memory to Trash", { ...project }, async (a) => {
  const { root, memory } = await configuredProject(a.project_path);
  if (memory !== path.join(root, ".uncamp", "memory"))
    throw new SchemaError("memory is stored at a nonstandard project path; refusing to clear an ambiguous location");
  try {
    await access(memory);
  } catch {
    return { ok: true, project_path: root, status: "already_clear" };
  }
  const script =
    'import Foundation\nlet url = URL(fileURLWithPath: CommandLine.arguments[1])\nvar result: NSURL?\ndo { try FileManager.default.trashItem(at: url, resultingItemURL: &result); print(result?.path ?? "") } catch { fputs("\\(error)\\n", stderr); exit(1) }';
  const r = spawnSync("swift", ["-", memory], { input: script, encoding: "utf8" });
  if (r.status !== 0) throw new Error(r.stderr || "Trash move failed");
  return {
    ok: true,
    project_path: root,
    status: "moved_to_trash",
    trash_path: r.stdout.trim(),
    actions: ["moved project memory to Trash"],
  };
});
tool("uncamp_list_memory", "List current memory entries", project, async (a) => {
  const { root } = await configuredProject(a.project_path);
  return listMemory(root);
});
tool("uncamp_view_memory", "View a memory entry and its revisions", { ...project, item_id: z.string() }, async (a) => {
  const { root } = await configuredProject(a.project_path);
  return viewMemory(root, a.item_id);
});
tool(
  "uncamp_edit_memory",
  "Revise a memory entry with user words",
  {
    ...project,
    item_id: z.string(),
    base_event_id: z.string(),
    recommendations: z.array(obj),
    reason: z.string(),
    sources: z.array(z.string()),
  },
  async (a) => {
    const { root } = await configuredProject(a.project_path);
    return editMemory(root, a);
  },
);
tool(
  "uncamp_delete_memory",
  "Move a memory entry and its history to Trash with user words",
  { ...project, item_id: z.string(), reason: z.string(), sources: z.array(z.string()) },
  async (a) => {
    const { root } = await configuredProject(a.project_path);
    return deleteMemory(root, a);
  },
);
export async function startServer() {
  await server.connect(new StdioServerTransport());
}
