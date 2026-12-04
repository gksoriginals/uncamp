#!/usr/bin/env node
import { readFile } from "node:fs/promises";
import { projectRegister } from "./projectRoot.js";
import { configureProject, runInstall, runUninstall, unconfigureProject } from "./setup.js";
const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
const args = process.argv.slice(2);
const help =
  "uncamp commands: install [--host codex,claude,cursor] [--dry-run], uninstall [--host ...] [--dry-run], project register <path>, project setup <path> --host <h> [--mode local], project remove <path>, mcp";
try {
  if (args[0] === "--version" || args[0] === "-v") {
    console.log(pkg.version);
  } else if (args[0] === "--help" || args[0] === "-h" || !args.length) {
    console.log(help);
  } else if (args[0] === "project" && args[1] === "register" && args[2]) {
    await projectRegister(args[2]);
  } else if (args[0] === "project" && args[1] === "setup" && args[2]) {
    const h = args[args.indexOf("--host") + 1];
    console.log(
      JSON.stringify(
        await configureProject(args[2], [h], args.includes("--mode") ? args[args.indexOf("--mode") + 1] : "local"),
      ),
    );
  } else if (args[0] === "project" && args[1] === "remove" && args[2]) {
    console.log(JSON.stringify(await unconfigureProject(args[2])));
  } else if (args[0] === "install" || args[0] === "uninstall") {
    const hostsArg =
      args.find((a) => a.startsWith("--host="))?.split("=")[1] ??
      (args.includes("--host") ? args[args.indexOf("--host") + 1] : undefined);
    const dry = args.includes("--dry-run");
    const result =
      args[0] === "install"
        ? await runInstall(hostsArg?.split(","), dry)
        : await runUninstall(hostsArg?.split(","), dry);
    console.log(
      JSON.stringify({
        status: dry ? "dry-run" : args[0] === "install" ? "installed" : "uninstalled",
        actions: result,
      }),
    );
  } else if (args[0] === "mcp") {
    const { startServer } = await import("./mcp/server.js");
    await startServer();
  } else throw new Error(help);
} catch (e) {
  console.error(e instanceof Error ? e.message : String(e));
  process.exitCode = 2;
}
