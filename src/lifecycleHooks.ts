import path from "node:path";
import { fileURLToPath } from "node:url";

type HookHost = "claude" | "codex" | "cursor" | "portable";

/** Give the agent a stable seed for its Uncamp task without guessing task boundaries. */
export function runSessionStartHook(host: HookHost, input: Record<string, unknown>): object {
  const sessionId = input.session_id ?? input.conversation_id ?? input.thread_id;
  if (typeof sessionId !== "string" || !/^[a-zA-Z0-9_-]{1,120}$/.test(sessionId)) return {};
  const text = `If you use uncamp in this conversation, use the host session ID as the initial session_id: ${sessionId}. Reuse the active session_id returned by uncamp calls, and after finish_project_review use its next_session_id for later work. Record each independently addressable resource with its own record_resource_identity call; never bundle multiple identities into one resource row.`;
  if (host === "cursor") return { additional_context: text };
  return { hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: text } };
}

export function runLifecycleHook(host: HookHost, input: Record<string, unknown>) {
  return runSessionStartHook(host, input);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const host = process.argv[2] as HookHost;
  const event = process.argv[3];
  if (!["claude", "codex", "cursor", "portable"].includes(host) || event !== "session-start") process.exit(0);
  let input: Record<string, unknown> = {};
  try { input = JSON.parse(await new Promise<string>((resolve, reject) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => { data += chunk; });
    process.stdin.on("end", () => resolve(data));
    process.stdin.on("error", reject);
  })); } catch { process.exit(0); }
  try { process.stdout.write(JSON.stringify(runLifecycleHook(host, input)) + "\n"); }
  catch { process.stdout.write("{}\n"); }
}
