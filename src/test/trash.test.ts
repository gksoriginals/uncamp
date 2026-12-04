import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, access, symlink } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import os from "node:os";
import path from "node:path";
import { fingerprint, moveToTrash, isNeverDelete } from "../trash.js";
const temp = () => mkdtemp(path.join(os.tmpdir(), "uncamp-trash-"));
function trash(t: import("node:test").TestContext, root: string) {
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => (old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old)));
}
test("retirement needs exact consent and fingerprint; verified moves retain contents", async (t) => {
  const root = await temp();
  trash(t, root);
  const file = path.join(root, "out.txt");
  await writeFile(file, "output");
  const fp = await fingerprint(file);
  await assert.rejects(moveToTrash(root, "out.txt", fp), /approval/);
  await assert.rejects(moveToTrash(root, "out.txt", fp, { consent: ["different.txt"] }), /approval/);
  await writeFile(file, "updated");
  await assert.rejects(moveToTrash(root, "out.txt", fp, { consent: ["out.txt"] }), /fingerprint/);
  const destination = await moveToTrash(root, "out.txt", await fingerprint(file), { consent: ["out.txt"] });
  assert.equal(await readFile(destination, "utf8"), "updated");
  await assert.rejects(access(file));
});
test("tracked descendants, protected names, project root and outside paths stay untouched", async (t) => {
  const root = await temp();
  trash(t, root);
  execFileSync("git", ["init", "--quiet", root]);
  await mkdir(path.join(root, "src"));
  await writeFile(path.join(root, "src/a.txt"), "source");
  execFileSync("git", ["-C", root, "add", "src/a.txt"]);
  await assert.rejects(
    moveToTrash(root, "src", await fingerprint(path.join(root, "src")), { consent: ["src"] }),
    /tracked/,
  );
  await writeFile(path.join(root, ".env"), "private");
  await assert.rejects(
    moveToTrash(root, ".env", await fingerprint(path.join(root, ".env")), { consent: [".env"] }),
    /never-delete/,
  );
  for (const relative of [".", "../other"])
    await assert.rejects(moveToTrash(root, relative, "x", { consent: [relative] }), /outside/);
  assert.equal(isNeverDelete(path.join(os.homedir(), "Documents/x")), true);
});
test("symlinked parents cannot redirect approved paths outside the project", async (t) => {
  const root = await temp(),
    outside = await temp();
  trash(t, root);
  await writeFile(path.join(outside, "x"), "unrelated");
  await symlink(outside, path.join(root, "link"));
  await assert.rejects(
    moveToTrash(root, "link/x", await fingerprint(path.join(outside, "x")), { consent: ["link/x"] }),
    /symlinked parent/,
  );
  await access(path.join(outside, "x"));
});
test("memory notes, revision directories and whole memory share checked Trash mechanics", async (t) => {
  const root = await temp();
  trash(t, root);
  const dir = path.join(root, ".uncamp/memory");
  await mkdir(path.join(dir, ".history/service.md"), { recursive: true });
  await writeFile(path.join(dir, "service.md"), "# Service\n## After task\nStop.");
  for (const relative of [".uncamp/memory/service.md", ".uncamp/memory/.history/service.md", ".uncamp/memory"]) {
    const file = path.join(root, relative),
      fp = await fingerprint(file);
    await assert.rejects(moveToTrash(root, relative, fp, { consent: [relative] }), /uncamp-state/);
    const dest = await moveToTrash(root, relative, fp, { consent: [relative], allowMemory: true });
    await access(dest);
  }
  await writeFile(path.join(root, ".uncamp/preferences.json"), "{}");
  await assert.rejects(
    moveToTrash(root, ".uncamp/preferences.json", "x", { consent: [".uncamp/preferences.json"], allowMemory: true }),
    /uncamp-state/,
  );
});
