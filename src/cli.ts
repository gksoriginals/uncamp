#!/usr/bin/env node
import { readFile } from "node:fs/promises";
import { UsageError, parseArgs } from "./cliArgs.js";
import { projectRegister } from "./projectRoot.js";
import { configureProject, runInstall, runUninstall, unconfigureProject } from "./setup.js";

try {
  const parsed = parseArgs(process.argv.slice(2));
  if (parsed.kind === "version") {
    const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
    console.log(pkg.version);
  } else if (parsed.kind === "help") {
    console.log(parsed.text);
  } else if (parsed.command === "project register") {
    await projectRegister(parsed.positionals[0]);
  } else if (parsed.command === "project setup") {
    console.log(JSON.stringify(await configureProject(parsed.positionals[0], [parsed.host as string])));
  } else if (parsed.command === "project remove") {
    console.log(JSON.stringify(await unconfigureProject(parsed.positionals[0])));
  } else if (parsed.command === "install" || parsed.command === "uninstall") {
    const hosts = parsed.host?.split(",");
    const result =
      parsed.command === "install" ? await runInstall(hosts, parsed.dry) : await runUninstall(hosts, parsed.dry);
    console.log(
      JSON.stringify({
        status: parsed.dry ? "dry-run" : parsed.command === "install" ? "installed" : "uninstalled",
        actions: result,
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
