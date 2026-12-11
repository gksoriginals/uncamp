import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
const VERSION_RE = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/;
const HOSTS = new Set(["claude", "codex", "cursor"]);
function writeJson(file, value) {
    mkdirSync(path.dirname(file), { recursive: true, mode: 0o700 });
    writeFileSync(file, JSON.stringify(value) + "\n", { mode: 0o600 });
}
const [version, hostList, uncampHome, lockFile, statusFile] = process.argv.slice(2);
const startedAt = Date.now();
let success = false;
try {
    const hosts = hostList.split(",").filter((host) => HOSTS.has(host));
    if (!VERSION_RE.test(version) || !hosts.length)
        throw new Error("invalid automatic update request");
    const result = spawnSync("npx", ["--yes", `uncamp@${version}`, "install", "--host", hosts.join(",")], {
        cwd: os.homedir(),
        env: { ...process.env, UNCAMP_AUTO_UPDATE_IN_PROGRESS: "1" },
        encoding: "utf8",
        timeout: 5 * 60 * 1000,
        maxBuffer: 1024 * 1024,
    });
    if (result.error || result.status !== 0)
        throw new Error("automatic install command failed");
    const outcome = JSON.parse(result.stdout || "{}");
    if (outcome.status !== "installed" || !Array.isArray(outcome.actions) || outcome.actions.some((action) => typeof action === "string" && action.includes("CLI unavailable or failed")))
        throw new Error("automatic install did not refresh every previously managed host");
    success = true;
    const checkFile = path.join(uncampHome, "update-check.json");
    let check = {};
    try {
        check = JSON.parse(readFileSync(checkFile, "utf8"));
    }
    catch { }
    writeJson(checkFile, { ...check, checked_at: Date.now(), latest_version: version });
}
catch {
    // A failed background install is surfaced at the next SessionStart with the manual recovery command.
}
finally {
    writeJson(statusFile, { version, status: success ? "installed" : "failed", started_at: startedAt, finished_at: Date.now() });
    try {
        unlinkSync(lockFile);
    }
    catch { }
}
