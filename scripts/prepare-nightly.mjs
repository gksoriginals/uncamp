// Runs only in the release checkout. Keep branch manifests at their development version.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const env = process.env;
if (env.GITHUB_EVENT_NAME !== "workflow_dispatch" || env.GITHUB_REF !== "refs/heads/codex/cleanup-scope"
    || env.GITHUB_REPOSITORY !== "gksoriginals/uncamp" || env.RELEASE_TAG !== "nightly"
    || ![env.GITHUB_RUN_NUMBER, env.GITHUB_RUN_ATTEMPT].every(v => /^[1-9]\d*$/.test(v ?? "")))
  throw new Error("Nightly requires a manual dispatch on the experimental branch");
const pkg = JSON.parse(readFileSync("package.json", "utf8"));
if (pkg.name !== "uncamp" || !/^\d+\.\d+\.\d+$/.test(pkg.version))
  throw new Error("Expected the uncamp development package");
const [major, minor] = pkg.version.split(".");
const day = new Date().toISOString().slice(0, 10).replaceAll("-", "");
const version = `${major}.${Number(minor) + 1}.0-nightly.${day}.${env.GITHUB_RUN_NUMBER}.${env.GITHUB_RUN_ATTEMPT}`;
execFileSync("npm", ["version", version, "--no-git-tag-version", "--ignore-scripts"], { stdio: "inherit" });
execFileSync("npm", ["run", "sync"], { stdio: "inherit" });
