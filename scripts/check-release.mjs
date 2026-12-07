import { readFileSync, appendFileSync } from "node:fs";
import { resolveReleaseMode } from "./release-policy.mjs";

const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url)));
const lock = JSON.parse(readFileSync(new URL("../package-lock.json", import.meta.url)));
const event = process.env.GITHUB_EVENT_NAME;
let release;

if (event === "workflow_dispatch" && process.env.RELEASE_PUBLISH === "true") {
  const repository = process.env.GITHUB_REPOSITORY;
  const token = process.env.GITHUB_TOKEN;
  if (!repository || !token) throw new Error("Manual publishing requires GitHub repository and token context");
  const tag = process.env.RELEASE_TAG ?? "";
  const response = await fetch(`https://api.github.com/repos/${repository}/releases/tags/${encodeURIComponent(tag)}`, {
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
    },
  });
  if (!response.ok) throw new Error(`Could not verify GitHub release (${response.status})`);
  release = await response.json();
}

const { dryRun } = resolveReleaseMode({
  event,
  version: pkg.version,
  lockVersion: lock.version,
  rootLockVersion: lock.packages[""]?.version,
  tag: process.env.RELEASE_TAG,
  prerelease: process.env.RELEASE_PRERELEASE,
  draft: process.env.RELEASE_DRAFT,
  manualPublish: process.env.RELEASE_PUBLISH,
  release,
});

if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, `dry_run=${dryRun}\nversion=${pkg.version}\n`);
console.log(`${dryRun ? "Dry run only" : "Release validated"}: ${pkg.name}@${pkg.version}`);
