import { createReadStream, existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const readOnlyUncampTools = new Set(["review_recorded_resources", "list_resource_guidance", "read_resource_guidance"]);
const uncampName = (name) => name.split("__").at(-1) ?? name;
const isUncampTool = (name) => /(?:^|__)project_resources__(?:[a-z_]+)$/.test(name) || name.startsWith("uncamp__");
/** Return data paths Claude/Codex/Cursor expose without assuming a host transcript schema. */
function transcriptPath(input, host) {
    return input.transcript_path ?? (host === "cursor" ? process.env.CURSOR_TRANSCRIPT_PATH : undefined);
}
function contentParts(value) {
    if (Array.isArray(value))
        return value;
    if (typeof value === "string")
        return [{ type: "text", text: value }];
    return [];
}
function userPromptEvent(event) {
    if (event?.type === "user" && event?.message && contentParts(event.message.content).some((part) => part?.type === "tool_result" || part?.type === "tool-result"))
        return false;
    if (event?.type === "user" && event?.message) {
        const content = contentParts(event.message.content);
        return content.some((part) => part?.type !== "tool_result" && part?.type !== "tool-result");
    }
    if (event?.role === "user" && contentParts(event.content).some((part) => part?.type === "tool_result" || part?.type === "tool-result"))
        return false;
    if (event?.role === "user") {
        const content = contentParts(event.content);
        return content.some((part) => part?.type !== "tool_result" && part?.type !== "tool-result");
    }
    const payload = event?.payload;
    return payload?.type === "user_message" || payload?.type === "user_prompt";
}
function toolCalls(event) {
    const candidates = [];
    const visit = (value, depth = 0) => {
        if (!value || typeof value !== "object" || depth > 8)
            return;
        if (Array.isArray(value)) {
            for (const child of value)
                visit(child, depth + 1);
            return;
        }
        const kind = String(value.type ?? value.kind ?? "").toLowerCase();
        const name = value.name ?? value.toolName ?? value.tool_name;
        if (typeof name === "string" && (kind.includes("tool") || kind === "function_call" || kind === "function-call")) {
            candidates.push({
                id: value.id ?? value.tool_use_id ?? value.toolCallId ?? value.call_id,
                name,
            });
        }
        for (const [key, child] of Object.entries(value))
            if (key !== "message")
                visit(child, depth + 1);
        if (value.message && typeof value.message === "object")
            visit(value.message, depth + 1);
    };
    visit(event);
    return candidates;
}
function toolResults(event) {
    const candidates = [];
    const visit = (value, depth = 0) => {
        if (!value || typeof value !== "object" || depth > 8)
            return;
        if (Array.isArray(value)) {
            for (const child of value)
                visit(child, depth + 1);
            return;
        }
        const kind = String(value.type ?? value.kind ?? "").toLowerCase();
        if (kind === "tool_result" || kind === "tool-result" || kind === "function_call_output") {
            const raw = value.content ?? value.result ?? value.output ?? value;
            const text = typeof raw === "string" ? raw : JSON.stringify(raw);
            candidates.push({
                id: value.tool_use_id ?? value.toolCallId ?? value.call_id ?? value.id,
                failed: value.is_error === true || value.isError === true || /"(?:error|status)"\s*:\s*"(?:true|failed|unresolved)"/i.test(text),
                text,
            });
        }
        for (const [key, child] of Object.entries(value))
            if (key !== "message")
                visit(child, depth + 1);
        if (value.message && typeof value.message === "object")
            visit(value.message, depth + 1);
    };
    visit(event);
    if (candidates.length)
        return candidates;
    // Codex can emit function_call_output as a response item whose output is a plain string.
    const payload = event?.payload;
    if (payload?.type === "function_call_output") {
        const text = String(payload.output ?? "");
        return [{ id: payload.call_id, failed: /"(?:error|status)"\s*:\s*"(?:true|failed|unresolved)"/i.test(text), text }];
    }
    return [];
}
/** Analyze only the current user turn. Prior closed reviews never satisfy a later turn. */
export function needsCurrentTurnReview(events) {
    let taskActivity = false;
    let pendingFinish = new Set();
    let needsReview = false;
    for (const event of events) {
        if (userPromptEvent(event)) {
            taskActivity = false;
            pendingFinish = new Set();
            needsReview = false;
            continue;
        }
        const calls = toolCalls(event);
        if (calls.length) {
            for (const call of calls) {
                const name = uncampName(call.name);
                if (isUncampTool(call.name) && readOnlyUncampTools.has(name))
                    continue;
                taskActivity = true;
                needsReview = true;
                if (name === "finish_project_review" && call.id) {
                    pendingFinish.add(call.id);
                }
            }
            continue;
        }
        const results = toolResults(event);
        if (results.length) {
            for (const result of results) {
                if (result.id && pendingFinish.has(result.id)) {
                    pendingFinish.delete(result.id);
                    const closed = !result.failed && /"status"\s*:\s*"closed"/.test(result.text);
                    needsReview = !closed;
                }
            }
        }
    }
    return taskActivity && needsReview;
}
function currentTurnHasUncampCall(events) {
    let found = false;
    for (const event of events) {
        if (userPromptEvent(event)) {
            found = false;
            continue;
        }
        if (toolCalls(event).some((call) => isUncampTool(call.name)))
            found = true;
    }
    return found;
}
async function readTranscript(file) {
    const events = [];
    const input = createInterface({ input: createReadStream(file), crlfDelay: Infinity });
    for await (const line of input) {
        try {
            events.push(JSON.parse(line));
        }
        catch { /* Ignore a partially written final line. */ }
    }
    return events;
}
async function hasProjectState(cwd) {
    const roots = new Set();
    try {
        roots.add(execFileSync("git", ["-C", cwd, "rev-parse", "--show-toplevel"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim());
    }
    catch {
        roots.add(path.resolve(cwd));
    }
    try {
        const common = execFileSync("git", ["-C", cwd, "rev-parse", "--git-common-dir"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
        const absolute = path.resolve(cwd, common);
        roots.add(path.dirname(absolute));
    }
    catch { /* Non-git project. */ }
    for (const root of roots) {
        for (let current = root;; current = path.dirname(current)) {
            if (existsSync(path.join(current, ".uncamp", "opt-out")))
                return false;
            try {
                const prefs = JSON.parse(await readFile(path.join(current, ".uncamp", "preferences.json"), "utf8"));
                if (prefs.configured === true)
                    return true;
            }
            catch { /* Not an enabled uncamp project. */ }
            if (path.dirname(current) === current)
                break;
        }
    }
    return false;
}
function context(host, sessionId) {
    const text = `If you use uncamp in this conversation, use the host session ID as the initial session_id: ${sessionId}. Reuse the active session_id returned by uncamp calls, and after finish_project_review use its next_session_id for later work. Record each independently addressable resource with its own record_resource_identity call; never bundle multiple identities into one resource row.`;
    if (host === "cursor")
        return { additional_context: text };
    return { hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: text } };
}
async function stop(host, input) {
    const file = transcriptPath(input, host);
    const cwd = input.cwd ?? process.env.CURSOR_PROJECT_DIR ?? process.cwd();
    if (!file || !existsSync(file))
        return host === "cursor" ? {} : { hookSpecificOutput: { hookEventName: "Stop", additionalContext: "Uncamp stop review could not inspect a transcript; follow the session-end skill when applicable." } };
    const events = await readTranscript(file);
    if (!needsCurrentTurnReview(events))
        return {};
    const hasUncampCall = currentTurnHasUncampCall(events);
    if (!(await hasProjectState(cwd)) && !hasUncampCall)
        return {};
    const reason = "Before finishing, follow uncamp-session-end for the current task: review recorded and older project resources, reconcile candidates from this task, record one exact identity per independently addressable resource, perform only evidence-backed authorized actions, verify outcomes, and close with finish_project_review. The hook performs no project action.";
    if (host === "cursor") {
        if (input.status !== "completed" || (input.loop_count ?? 0) > 0)
            return {};
        return { followup_message: reason };
    }
    if (input.stop_hook_active)
        return { systemMessage: "Uncamp review remains unclosed after a stop-hook continuation. State clearly that review/cleanup is pending; do not imply it happened." };
    return { decision: "block", reason };
}
export async function runLifecycleHook(host, event, input) {
    if (event === "session-start") {
        const id = input.session_id ?? input.conversation_id ?? input.thread_id;
        return typeof id === "string" && /^[a-zA-Z0-9_-]{1,120}$/.test(id) ? context(host, id) : {};
    }
    return stop(host, input);
}
if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
    const host = process.argv[2];
    const event = process.argv[3];
    if (!["claude", "codex", "cursor", "portable"].includes(host) || !["session-start", "stop"].includes(event))
        process.exit(0);
    let input = {};
    try {
        input = JSON.parse(await new Promise((resolve, reject) => {
            let data = "";
            process.stdin.setEncoding("utf8");
            process.stdin.on("data", (chunk) => { data += chunk; });
            process.stdin.on("end", () => resolve(data));
            process.stdin.on("error", reject);
        }));
    }
    catch {
        process.exit(0);
    }
    try {
        process.stdout.write(JSON.stringify(await runLifecycleHook(host, event, input)) + "\n");
    }
    catch {
        process.stdout.write("{}\n");
    }
}
