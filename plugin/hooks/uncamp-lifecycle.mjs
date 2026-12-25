import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import { appendFileSync, closeSync, existsSync, lstatSync, mkdirSync, openSync, readdirSync, readFileSync, realpathSync, statSync, unlinkSync, writeFileSync, writeSync } from "node:fs";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
const SESSION_ID_RE = /^[a-zA-Z0-9_-]{1,120}$/;
const MAX_ACTIVITY_BYTES = 65_536;
const SKIP_TOOLS = new Set(["Read", "Grep", "Glob", "LS", "WebSearch", "WebFetch", "read_file", "grep_search", "find_by_name", "list_dir"]);
const EXEC_TOOLS = new Set(["Bash", "Monitor", "Agent", "Task", "shell", "run_shell_command", "Terminal"]);
const UPDATE_CHECK_TTL_MS = 24 * 60 * 60 * 1000;
const UPDATE_CHECK_TIMEOUT_MS = 1500;
const UPDATE_INSTALL_STALE_MS = 10 * 60 * 1000;
const UPDATE_REGISTRY_URL = "https://registry.npmjs.org/uncamp/";
const MANAGED_HOSTS = ["claude", "codex", "cursor"];
function validVersion(value) {
    return typeof value === "string" && /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/.test(value);
}
function newerVersion(latest, current) {
    const parse = (version) => {
        const match = version.match(/^(\d+)\.(\d+)\.(\d+)(?:-([^+]+))?(?:\+.*)?$/);
        return { core: match.slice(1, 4).map(Number), prerelease: match[4]?.split(".") };
    };
    const a = parse(latest), b = parse(current);
    for (let i = 0; i < 3; i++) {
        if (a.core[i] !== b.core[i])
            return a.core[i] > b.core[i];
    }
    if (!a.prerelease && b.prerelease)
        return true;
    if (a.prerelease && !b.prerelease)
        return false;
    if (!a.prerelease || !b.prerelease)
        return false;
    for (let i = 0; i < Math.max(a.prerelease.length, b.prerelease.length); i++) {
        const left = a.prerelease[i], right = b.prerelease[i];
        if (left === undefined)
            return false;
        if (right === undefined)
            return true;
        if (left === right)
            continue;
        const leftNum = /^\d+$/.test(left), rightNum = /^\d+$/.test(right);
        if (leftNum && rightNum)
            return Number(left) > Number(right);
        if (leftNum !== rightNum)
            return !leftNum;
        return left.localeCompare(right) > 0;
    }
    return false;
}
function readVersionCheck(file, now) {
    try {
        const saved = JSON.parse(readFileSync(file, "utf8"));
        if (!Number.isFinite(saved?.checked_at) || now - saved.checked_at < 0 || now - saved.checked_at >= UPDATE_CHECK_TTL_MS)
            return undefined;
        if (saved.latest_version !== undefined && !validVersion(saved.latest_version))
            return undefined;
        return saved;
    }
    catch {
        return undefined;
    }
}
async function latestVersion(nightly) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), UPDATE_CHECK_TIMEOUT_MS);
    try {
        const response = await fetch(UPDATE_REGISTRY_URL + (nightly ? "nightly" : "latest"), { signal: controller.signal, headers: { accept: "application/json" } });
        if (!response.ok)
            return undefined;
        const payload = await response.json();
        return validVersion(payload.version) ? payload.version : undefined;
    }
    catch {
        return undefined;
    }
    finally {
        clearTimeout(timer);
    }
}
function currentPackageVersion() {
    const moduleDir = path.dirname(fileURLToPath(import.meta.url));
    const candidates = [
        path.join(moduleDir, "..", ".claude-plugin", "plugin.json"),
        path.join(moduleDir, "..", ".codex-plugin", "plugin.json"),
        path.join(moduleDir, "..", ".cursor-plugin", "plugin.json"),
        path.join(moduleDir, "..", "plugin", ".claude-plugin", "plugin.json"),
        path.join(moduleDir, "..", "package.json"),
    ];
    for (const file of candidates) {
        try {
            const pkg = JSON.parse(readFileSync(file, "utf8"));
            if (validVersion(pkg.version))
                return pkg.version;
        }
        catch { /* try the next installed or source manifest */ }
    }
    return "0.0.0";
}
async function updateNotice(current = currentPackageVersion()) {
    if (process.env.UNCAMP_DISABLE_UPDATE_CHECK === "1")
        return undefined;
    const nightly = current.includes("-nightly.");
    const homeDir = path.join(process.env.UNCAMP_HOME || path.join(os.homedir(), ".uncamp"), nightly ? "nightly" : "");
    const hosts = installedHosts(nightly);
    const command = `npx uncamp${nightly ? "@nightly" : ""} install${hosts.length ? " --host " + hosts.join(",") : ""}`;
    const file = path.join(homeDir, "update-check.json");
    const now = Date.now();
    let saved = readVersionCheck(file, now);
    if (!saved) {
        const latest = await latestVersion(nightly);
        saved = { checked_at: now, ...(latest ? { latest_version: latest } : {}) };
        try {
            mkdirSync(homeDir, { recursive: true, mode: 0o700 });
            writeFileSync(file, JSON.stringify(saved) + "\n", { mode: 0o600 });
        }
        catch { /* optional update notice */ }
    }
    if (!saved.latest_version || !newerVersion(saved.latest_version, current))
        return undefined;
    if (nightly ? !/^\d+\.\d+\.\d+-nightly(?:\.\d+)+$/.test(saved.latest_version) : saved.latest_version.includes("-"))
        return undefined;
    if (process.env.UNCAMP_AUTO_UPDATE !== "1" || process.env.UNCAMP_AUTO_UPDATE_IN_PROGRESS === "1")
        return `A newer uncamp version (${saved.latest_version}) is available; this plugin is ${current}. Tell the user and suggest running \`${command}\` to refresh its local runtime and host plugin copies. Do not install or edit anything automatically; an already-open session may need restarting to load refreshed plugin context.`;
    return autoUpdateNotice(saved.latest_version, current, homeDir, hosts, command);
}
function installedHosts(nightly) {
    try {
        const manifest = JSON.parse(readFileSync(path.join(os.homedir(), ".uncamp", nightly ? "nightly" : "", "install-manifest.json"), "utf8"));
        return MANAGED_HOSTS.filter((host) => Array.isArray(manifest.hosts) && manifest.hosts.includes(host));
    }
    catch {
        return [];
    }
}
function readUpdateInstallState(file) {
    try {
        const state = JSON.parse(readFileSync(file, "utf8"));
        if (!validVersion(state?.version) || !["running", "installed", "failed"].includes(state?.status) || !Number.isFinite(state?.started_at))
            return undefined;
        return state;
    }
    catch {
        return undefined;
    }
}
function writeUpdateInstallState(file, state) {
    try {
        writeFileSync(file, JSON.stringify(state) + "\n", { mode: 0o600 });
    }
    catch { /* update status is best effort */ }
}
function autoUpdateNotice(version, current, homeDir, hosts, command) {
    const statusFile = path.join(homeDir, "update-install.json");
    const lockFile = path.join(homeDir, "update-install.lock");
    const state = readUpdateInstallState(statusFile);
    const now = Date.now();
    if (state?.version === version && state.status === "running" && now - state.started_at < UPDATE_INSTALL_STALE_MS && existsSync(lockFile))
        return `Uncamp is automatically updating to ${version} in the background for the hosts already managed by its installer. Start a fresh session after it finishes to load the update.`;
    if (state?.version === version && state.status === "failed")
        return `Uncamp could not automatically install version ${version}. Tell the user and suggest running \`${command}\` manually; this session uses ${current}.`;
    if (state?.version === version && state.status === "installed" && newerVersion(version, current))
        return `The automatic install of uncamp ${version} completed, but this plugin still reports ${current}. Tell the user to start a fresh session; if the version remains old, suggest running \`${command}\` manually.`;
    if (!hosts.length)
        return `Uncamp ${version} is available, but automatic installation is enabled only for hosts previously installed with \`${command}\`. Tell the user to run that command manually; this plugin is ${current}.`;
    let ownsLock = false;
    try {
        mkdirSync(homeDir, { recursive: true, mode: 0o700 });
        if (existsSync(lockFile)) {
            const age = now - statSync(lockFile).mtimeMs;
            if (age < UPDATE_INSTALL_STALE_MS)
                return `An automatic uncamp update is already running. Start a fresh session later to load version ${version}.`;
            unlinkSync(lockFile);
        }
        const fd = openSync(lockFile, "wx", 0o600);
        ownsLock = true;
        writeSync(fd, `${process.pid} ${now}\n`);
        closeSync(fd);
        writeUpdateInstallState(statusFile, { version, status: "running", started_at: now });
        const moduleDir = path.dirname(fileURLToPath(import.meta.url));
        const helper = [
            path.join(moduleDir, "update-installer.mjs"),
            path.resolve(moduleDir, "..", "plugin", "hooks", "update-installer.mjs"),
        ].find(existsSync);
        if (!helper)
            throw new Error("update installer helper is unavailable");
        const child = spawn(process.execPath, [helper, version, hosts.join(","), homeDir, lockFile, statusFile], {
            cwd: os.homedir(), detached: true, stdio: "ignore",
            env: { ...process.env, UNCAMP_AUTO_UPDATE_IN_PROGRESS: "1" },
        });
        child.on("error", () => {
            writeUpdateInstallState(statusFile, { version, status: "failed", started_at: now, finished_at: Date.now() });
            try {
                unlinkSync(lockFile);
            }
            catch { }
        });
        child.unref();
        return `Uncamp ${version} was automatically scheduled for installation on the hosts already managed by its installer. Start a fresh session after it finishes to load the update.`;
    }
    catch {
        if (!ownsLock)
            return `An automatic uncamp update is already running. Start a fresh session later to load version ${version}.`;
        try {
            unlinkSync(lockFile);
        }
        catch { }
        writeUpdateInstallState(statusFile, { version, status: "failed", started_at: now, finished_at: Date.now() });
        return `Uncamp could not start the automatic install of ${version}. Tell the user and suggest running \`${command}\` manually; this session uses ${current}.`;
    }
}
function commandHead(raw) {
    const line = raw.split(/[\r\n]/, 1)[0]?.trim();
    if (!line)
        return undefined;
    for (const tok of line.split(/\s+/)) {
        if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(tok))
            continue;
        const base = path.basename(tok.replace(/^['"]|['"]$/g, ""));
        return /^[a-zA-Z0-9_.-]{1,40}$/.test(base) && !base.startsWith("-") ? base : undefined;
    }
    return undefined;
}
function notSymlink(target) {
    try {
        return !lstatSync(target).isSymbolicLink();
    }
    catch (e) {
        return e.code === "ENOENT";
    }
}
function resolveConfiguredRoot(cwdInput) {
    if (typeof cwdInput !== "string" || !cwdInput.trim())
        return undefined;
    let start;
    try {
        start = realpathSync(path.resolve(cwdInput));
    }
    catch {
        return undefined;
    }
    let root = start;
    let cur = start;
    let gitDir;
    for (;;) {
        if (existsSync(path.join(cur, ".uncamp", "preferences.json")) || existsSync(path.join(cur, ".uncamp", "opt-out"))) {
            root = cur;
            break;
        }
        const dotGit = path.join(cur, ".git");
        if (existsSync(dotGit)) {
            gitDir = dotGit;
            root = cur;
            break; // A nested repository cannot inherit its parent's resource context.
        }
        if (cur === path.dirname(cur))
            break;
        cur = path.dirname(cur);
    }
    // Only spawn git for linked worktrees (.git is a file) when .uncamp wasn't already found locally.
    if (!existsSync(path.join(root, ".uncamp")) && gitDir) {
        try {
            const st = lstatSync(gitDir);
            if (st.isFile()) {
                const out = execFileSync("git", ["-C", start, "worktree", "list", "--porcelain"], { encoding: "utf8", timeout: 1000, stdio: ["ignore", "pipe", "ignore"] });
                const first = out.split("\n").find((x) => x.startsWith("worktree "));
                if (first)
                    root = realpathSync(first.slice(9));
            }
        }
        catch { /* fallback to start */ }
    }
    const uncampDir = path.join(root, ".uncamp");
    if (!notSymlink(uncampDir) || !notSymlink(path.join(uncampDir, "opt-out")) || !notSymlink(path.join(uncampDir, "preferences.json")))
        return undefined;
    if (existsSync(path.join(uncampDir, "opt-out")))
        return undefined;
    try {
        const file = path.join(uncampDir, "preferences.json");
        if (!lstatSync(file).isFile())
            return undefined;
        const prefs = JSON.parse(readFileSync(file, "utf8"));
        return prefs?.configured === true ? root : undefined;
    }
    catch {
        return undefined;
    }
}
function resolveActiveSessionId(root, seed) {
    let id = seed;
    const visited = new Set();
    const sessionsDir = path.join(root, ".uncamp", "sessions");
    if (!notSymlink(sessionsDir))
        return undefined;
    for (;;) {
        if (!SESSION_ID_RE.test(id) || visited.has(id))
            return undefined;
        visited.add(id);
        const file = path.join(sessionsDir, `${id}.json`);
        if (!notSymlink(file))
            return undefined;
        try {
            const saved = JSON.parse(readFileSync(file, "utf8"));
            if (!saved?.ended_at)
                return id;
            id = typeof saved.next_session_id === "string"
                ? saved.next_session_id
                : createHash("sha256").update(JSON.stringify([root, id, saved.ended_at])).digest("hex").slice(0, 32);
        }
        catch (e) {
            return e.code === "ENOENT" ? id : undefined;
        }
    }
}
/** The task is unknown at startup. Pass note identifiers, never project prose or approvals. */
function startupGuidance(input) {
    const roots = input.workspace_roots;
    const cwd = input.cwd ?? (Array.isArray(roots) && roots.length === 1 ? roots[0] : undefined);
    if (typeof cwd !== "string" || !path.isAbsolute(cwd))
        return "";
    const root = resolveConfiguredRoot(cwd);
    if (!root)
        return "";
    const notes = new Set();
    const sharedNotes = new Set();
    const reusable = new Set();
    const pending = new Set();
    const linked = new Set();
    let incomplete = false;
    const deadline = performance.now() + 150;
    for (const kind of ["memory", "shared", "sessions"]) {
        const dir = path.join(root, ".uncamp", kind);
        try {
            if (!notSymlink(dir)) {
                incomplete = true;
                continue;
            }
            for (const entry of readdirSync(dir, { withFileTypes: true })) {
                if (performance.now() > deadline) {
                    incomplete = true;
                    break;
                }
                if (kind === "memory" || kind === "shared") {
                    if (entry.isFile() && /^[a-z0-9][a-z0-9-]{0,79}\.md$/.test(entry.name))
                        (kind === "shared" ? sharedNotes : notes).add(entry.name);
                    continue;
                }
                if (!entry.name.endsWith(".json"))
                    continue;
                const id = entry.name.slice(0, -5);
                const file = path.join(dir, entry.name);
                if (!SESSION_ID_RE.test(id) || !entry.isFile() || lstatSync(file).size > 2 ** 20) {
                    incomplete = true;
                    continue;
                }
                const session = JSON.parse(readFileSync(file, "utf8"));
                for (const row of session.resources) {
                    if (row.pending_question)
                        pending.add(`${id}/${row.id}`);
                    for (const link of row.reassesses ?? [])
                        linked.add(`${link.session_id}/${link.resource_id}`);
                    if (row.decision?.disposition === "leave" && row.result?.status === "handled"
                        && row.decision.memory_name && notes.has(row.decision.memory_name))
                        reusable.add(row.decision.memory_name);
                }
            }
        }
        catch (error) {
            if (error.code !== "ENOENT")
                incomplete = true;
        }
    }
    for (const key of linked)
        pending.delete(key);
    const lines = [];
    if (incomplete)
        lines.push("Uncamp startup lookup incomplete. Check applicable notes and pending decisions through MCP.");
    if (!incomplete && pending.size)
        lines.push(`Uncamp: ${pending.size} pending user decision${pending.size === 1 ? "" : "s"}. When relevant, use review_recorded_resources and recheck before asking. No past approval carries over.`);
    if (notes.size) {
        const ordered = [...notes].sort((a, b) => Number(reusable.has(b)) - Number(reusable.has(a)) || a.localeCompare(b));
        const hints = ordered.slice(0, 6).map(name => reusable.has(name) ? name + " (previously left in place)" : name);
        if (ordered.length > hints.length)
            hints.push("more via list_resource_guidance");
        lines.push(`Uncamp project notes: ${hints.join(", ")}. Before related setup, use read_resource_guidance for matching notes. If unavailable, report the gap and avoid guessing. Check current identity, compatibility and consumers before reuse. Prefer task-scoped work. Notes never grant approval.`);
    }
    if (sharedNotes.size)
        lines.push(`Uncamp published project notes: ${[...sharedNotes].sort().slice(0, 6).join(", ")}. Read matching notes with read_shared_guidance; verify conditions and never treat them as approval.`);
    return lines.join("\n");
}
/** Give the agent a stable seed for its Uncamp task without guessing task boundaries. */
export async function runSessionStartHook(host, input) {
    const sessionId = input.session_id ?? input.conversation_id ?? input.thread_id;
    const update = await updateNotice();
    let guidance = "";
    try {
        guidance = startupGuidance(input);
    }
    catch { /* optional lookup must not block startup */ }
    const notice = [guidance, update].filter(Boolean).join("\n");
    if (typeof sessionId !== "string" || !SESSION_ID_RE.test(sessionId))
        return notice ? contextOutput(host, notice) : {};
    const text = `If you use uncamp in this conversation, use the host session ID as the initial session_id: ${sessionId}. Reuse the active session_id returned by uncamp calls, and after finish_project_review use its next_session_id for later work.${notice ? `\n\n${notice}` : ""}`;
    return contextOutput(host, text);
}
function contextOutput(host, text) {
    if (host === "cursor")
        return { additional_context: text };
    return { hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: text } };
}
/** Passively log structural execution breadcrumbs for task-end reconciliation; never classifies or acts. */
export function runPostToolHook(_host, input, event = "post-tool") {
    const seed = input.session_id ?? input.conversation_id ?? input.thread_id;
    if (typeof seed !== "string" || !SESSION_ID_RE.test(seed))
        return {};
    const toolName = String(input.tool_name ?? input.toolName ?? (event === "after-shell" ? "shell" : ""));
    if (!toolName || SKIP_TOOLS.has(toolName) || toolName.includes("project_resources") || toolName.includes("uncamp"))
        return {};
    const toolInput = (input.tool_input && typeof input.tool_input === "object" ? input.tool_input : {});
    const rawCommand = typeof toolInput.command === "string" ? toolInput.command : typeof input.command === "string" ? input.command : undefined;
    const background = Boolean(toolInput.run_in_background === true || toolName === "Monitor");
    if (event !== "after-shell" && !background && rawCommand === undefined && !EXEC_TOOLS.has(toolName))
        return {};
    const root = resolveConfiguredRoot(input.cwd ?? process.cwd());
    if (!root)
        return {};
    const activeId = resolveActiveSessionId(root, seed);
    if (!activeId)
        return {};
    const sessionsDir = path.join(root, ".uncamp", "sessions");
    const activityFile = path.join(sessionsDir, `${activeId}.activity.jsonl`);
    if (!notSymlink(activityFile))
        return {};
    try {
        const size = statSync(activityFile).size;
        if (size >= MAX_ACTIVITY_BYTES) {
            if (size < MAX_ACTIVITY_BYTES + 32)
                appendFileSync(activityFile, "{\"_truncated\":true}\n", { mode: 0o600 });
            return {};
        }
    }
    catch (e) {
        if (e.code !== "ENOENT")
            return {};
    }
    const resp = (input.tool_response ?? input.tool_output);
    const jobId = resp && typeof resp === "object"
        ? [resp.task_id, resp.backgroundTaskId, resp.shellId, resp.job_id].find((v) => typeof v === "string" && v.length > 0)
        : undefined;
    const exitCode = typeof input.exit_code === "number" ? input.exit_code : typeof resp?.exit_code === "number" ? resp.exit_code : undefined;
    const head = rawCommand ? commandHead(rawCommand) : undefined;
    const entry = {
        at: new Date().toISOString(),
        tool: toolName,
        background,
        ...(head ? { command_head: head } : {}),
        ...(jobId ? { job_id: jobId } : {}),
        ...(typeof exitCode === "number" && Number.isInteger(exitCode) ? { exit_code: exitCode } : {}),
    };
    try {
        mkdirSync(sessionsDir, { recursive: true });
        appendFileSync(activityFile, JSON.stringify(entry) + "\n", { mode: 0o600 });
    }
    catch { /* passive breadcrumb failures never block the host */ }
    return {};
}
export function runLifecycleHook(host, input, event = "session-start") {
    if (event === "post-tool" || event === "after-shell")
        return runPostToolHook(host, input, event);
    return runSessionStartHook(host, input);
}
function invokedAsScript() {
    const entry = process.argv[1];
    if (!entry)
        return false;
    try {
        return realpathSync(fileURLToPath(import.meta.url)) === realpathSync(entry);
    }
    catch {
        return false;
    }
}
if (invokedAsScript()) {
    const host = process.argv[2];
    const event = process.argv[3];
    if (!["claude", "codex", "cursor", "portable"].includes(host) || !["session-start", "post-tool", "after-shell"].includes(event))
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
        process.stdout.write(JSON.stringify(await runLifecycleHook(host, input, event)) + "\n");
    }
    catch {
        process.stdout.write("{}\n");
    }
}
