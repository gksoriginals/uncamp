import { execFileSync, spawnSync } from "node:child_process";
import path from "node:path";

export type ProcessFact = {
  pid: number;
  ppid: number;
  pgid: number;
  started_at: string;
  command: string;
  state: string;
};

/** Read process identities from the operating system process table. */
export function listProcesses(): ProcessFact[] {
  try {
    const output = execFileSync("ps", ["-axo", "pid=,ppid=,pgid=,lstart=,stat=,command="], { encoding: "utf8" });
    return output.split("\n").flatMap((line) => {
      const match = line.trim().match(/^(\d+)\s+(\d+)\s+(\d+)\s+(.{24})\s+(\S+)\s+(.*)$/);
      if (!match) return [];
      return [
        {
          pid: Number(match[1]),
          ppid: Number(match[2]),
          pgid: Number(match[3]),
          started_at: match[4]!,
          state: match[5]!,
          command: match[6]!,
        },
      ];
    });
  } catch {
    throw new Error("Cannot read the process table; process state is unresolved");
  }
}

const swiftInfo = `import Darwin
let pid = Int32(CommandLine.arguments[1]) ?? 0
var info = proc_bsdinfo()
let rc = proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, Int32(MemoryLayout<proc_bsdinfo>.size))
if rc <= 0 { exit(1) }
var buf = [CChar](repeating: 0, count: 4096)
let pathResult = proc_pidpath(pid, &buf, UInt32(buf.count))
let executable = pathResult > 0 ? String(decoding: buf.prefix(while: {$0 != 0}).map { UInt8(bitPattern: $0) }, as: UTF8.self) : ""
let name = withUnsafePointer(to: &info.pbi_comm) { $0.withMemoryRebound(to: CChar.self, capacity: 16) { String(cString: $0) } }
print("\\(pid)|\\(info.pbi_ppid)|\\(info.pbi_start_tvsec).\\(info.pbi_start_tvusec)|\\(name)|\\(executable)|\\(info.pbi_status)")`;

function nativeProcessFact(pid: number): ProcessFact | undefined {
  if (process.platform !== "darwin") return undefined;
  const home = process.env.UNCAMP_HOME || path.join(process.env.HOME || "~", ".uncamp");
  const result = spawnSync(
    "/usr/bin/swift",
    ["-module-cache-path", path.join(home, "runtime", ".swift-module-cache"), "-", String(pid)],
    { input: swiftInfo, encoding: "utf8", timeout: 10000 },
  );
  if (result.status !== 0 || !result.stdout?.trim()) return undefined;
  const [pidText, ppid, start, name, executable, status] = result.stdout.trim().split("|");
  if (Number(status) === 5) return undefined;
  return {
    pid: Number(pidText),
    ppid: Number(ppid),
    pgid: 0,
    started_at: String(start),
    command: `${name} ${executable}`.trim(),
    state: "S",
  };
}

/** Return the current process fact for a pid, if it exists. */
export function processFact(pid: number): ProcessFact | undefined {
  try {
    return listProcesses().find((process) => process.pid === pid);
  } catch {
    const fact = nativeProcessFact(pid);
    if (fact) return fact;
    try {
      process.kill(pid, 0);
    } catch (e: any) {
      if (e.code === "ESRCH") return undefined;
    }
    throw new Error(`Cannot verify process ${pid}; leave it untouched`);
  }
}

/** Check that a live process still has the noted identity and is not a zombie. */
export function identityMatches(live: ProcessFact, expected: any): boolean {
  return (
    !live.state.startsWith("Z") &&
    live.pid === Number(expected.pid) &&
    live.started_at === expected.started_at &&
    live.command === expected.command
  );
}

/** Find all descendants of a process using one process table reading. */
export function childrenOf(pid: number, rows = listProcesses()): number[] {
  const found = new Set<number>([pid]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const row of rows) {
      if (found.has(row.ppid) && !found.has(row.pid)) {
        found.add(row.pid);
        changed = true;
      }
    }
  }
  found.delete(pid);
  return [...found];
}

/** Resolve a port to its unique listening process. */
export function listeningPid(
  port: number,
  runner: (command: string, args: string[], options: { encoding: BufferEncoding }) => string = execFileSync,
): number {
  try {
    const output = runner("lsof", ["-nP", `-iTCP:${port}`, "-sTCP:LISTEN", "-t"], { encoding: "utf8" });
    const ids = [...new Set(output.trim().split(/\s+/).filter(Boolean).map(Number))];
    if (ids.length === 1) return ids[0]!;
    if (!ids.length) throw new Error(`nothing is listening on port ${port}`);
    throw new Error(`several processes listen on port ${port} (${ids.join(", ")}); pass the pid you started`);
  } catch (error: any) {
    throw new Error(error.message || `nothing is listening on port ${port}`);
  }
}

/** Signal only the captured identities, rechecking each immediately before every signal. */
export function stopProcess(pid: number, grace = 5, expected = processFact(pid)) {
  if (!expected) return { gone: true, stopped: false, also_stopped: [] };
  const rows = listProcesses(),
    live = rows.find((r) => r.pid === pid);
  if (!live || !identityMatches(live, expected)) return { gone: true, stopped: false, also_stopped: [] };
  const targets = [live, ...childrenOf(pid, rows).flatMap((child) => rows.filter((r) => r.pid === child))];
  const running = (target: ProcessFact) => {
    const now = processFact(target.pid);
    return !!now && identityMatches(now, target);
  };
  const signal = (target: ProcessFact, type: NodeJS.Signals) => {
    if (!running(target)) return;
    try {
      process.kill(target.pid, type);
    } catch (e: any) {
      if (e.code !== "ESRCH") throw e;
    }
  };
  // Descendants first, so a cooperative parent can reap them before exiting.
  for (const target of [...targets].reverse()) signal(target, "SIGTERM");
  const deadline = Date.now() + Math.max(0, grace) * 1000;
  while (Date.now() < deadline && targets.some(running))
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 80);
  for (const target of [...targets].reverse()) signal(target, "SIGKILL");
  const killDeadline = Date.now() + 1000;
  while (Date.now() < killDeadline && targets.some(running))
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 40);
  const gone = targets.every((target) => !running(target));
  return {
    gone,
    stopped: gone,
    also_stopped: targets
      .slice(1)
      .filter((target) => !running(target))
      .map((target) => target.pid),
  };
}
