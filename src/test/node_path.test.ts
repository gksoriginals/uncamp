import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { stableNodePath } from "../setup.js";

test("MCP entries use the stable Homebrew opt link instead of a versioned Cellar node", () => {
  const prefix = mkdtempSync(path.join(os.tmpdir(), "uncamp-brew-"));
  const cellar = path.join(prefix, "Cellar", "node@22", "22.1.0", "bin", "node");
  const stable = path.join(prefix, "opt", "node@22", "bin", "node");
  mkdirSync(path.dirname(stable), { recursive: true });
  writeFileSync(stable, "");
  assert.equal(stableNodePath(cellar), stable);
  assert.equal(
    stableNodePath(path.join(prefix, "Cellar", "node", "23.0.0", "bin", "node")),
    path.join(prefix, "Cellar", "node", "23.0.0", "bin", "node"),
  );
  assert.equal(stableNodePath("/usr/local/bin/node"), "/usr/local/bin/node");
});
