#!/usr/bin/env node
import { readFile } from "node:fs/promises";
import { UsageError, parseArgs } from "./cliArgs.js";
import { runInstall, runUninstall } from "./setup.js";

try {
  const parsed = parseArgs(process.argv.slice(2));
  if (parsed.kind === "version") {
    const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
    console.log(pkg.version);
  } else if (parsed.kind === "help") {
    console.log(parsed.text);
  } else if (parsed.command === "install" || parsed.command === "uninstall") {
    const hosts = parsed.host?.split(",");
    const result =
      parsed.command === "install" ? await runInstall(hosts, parsed.dry) : await runUninstall(hosts, parsed.dry);
    console.log(
      JSON.stringify({
        status: parsed.dry ? "dry-run" : parsed.command === "install" ? "installed" : "uninstalled",
        actions: result,
        ...(!parsed.dry && parsed.command === "install" ? { next: "Start a fresh agent session, then set up uncamp for the project and run an initial assessment. An already-open chat may not load the newly installed tools or review rule." } : {}),
      }),
    );
  } else {
    const { startServer } = await import("./mcp/server.js");
    await startServer();
  }
} catch (e) {
  const message = e instanceof Error ? e.message : String(e);
  console.error(e instanceof UsageError ? `uncamp: ${message}\nRun \`uncamp --help\` for usage.` : message);
  process.exitCode = 2;
}
