import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, mkdtempSync } from "node:fs";
import path from "node:path";
import os from "node:os";
const version = JSON.parse(readFileSync("package.json", "utf8")).version;
function check(overrides: Record<string, string | undefined>) {
  const output = path.join(mkdtempSync(path.join(os.tmpdir(), "uncamp-release-")), "output");
  const result = spawnSync(process.execPath, ["scripts/check-release.mjs"], {
    env: {
      ...process.env,
      GITHUB_EVENT_NAME: "release",
      RELEASE_TAG: `v${version}`,
      RELEASE_PRERELEASE: "false",
      RELEASE_DRAFT: "false",
      GITHUB_OUTPUT: output,
      ...overrides,
    },
    encoding: "utf8",
  });
  return { result, output: result.status === 0 ? readFileSync(output, "utf8") : "" };
}
test("stable release identity permits publishing only for the matching package version", () => {
  const { result, output } = check({});
  assert.equal(result.status, 0, result.stderr);
  assert.match(output, /dry_run=false/);
  for (const overrides of [
    { RELEASE_TAG: "v0.0.0-wrong" },
    { RELEASE_PRERELEASE: "true" },
    { RELEASE_DRAFT: "true" },
    { GITHUB_EVENT_NAME: "push" },
  ]) {
    assert.notEqual(check(overrides).result.status, 0);
  }
});
test("manual verification always disables publishing", () => {
  const { result, output } = check({ GITHUB_EVENT_NAME: "workflow_dispatch", RELEASE_TAG: "main" });
  assert.equal(result.status, 0, result.stderr);
  assert.match(output, /dry_run=true/);
});
