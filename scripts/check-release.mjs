import { readFileSync, appendFileSync } from "node:fs";
const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url)));
const lock = JSON.parse(readFileSync(new URL("../package-lock.json", import.meta.url)));
if (lock.version !== pkg.version || lock.packages[""].version !== pkg.version) {
  throw new Error("package.json and package-lock.json versions must match");
}
const event = process.env.GITHUB_EVENT_NAME;
const dryRun = event === "workflow_dispatch";
if (!dryRun) {
  if (event !== "release") throw new Error("Publishing requires a published GitHub release");
  if (process.env.RELEASE_TAG !== `v${pkg.version}`) throw new Error(`Release tag must be v${pkg.version}`);
  if (
    process.env.RELEASE_PRERELEASE !== "false" ||
    process.env.RELEASE_DRAFT !== "false" ||
    !/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(pkg.version)
  ) {
    throw new Error("Only published stable releases are eligible; drafts and prereleases are not published");
  }
}
if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, `dry_run=${dryRun}\nversion=${pkg.version}\n`);
console.log(`${dryRun ? "Dry run only" : "Release validated"}: ${pkg.name}@${pkg.version}`);
