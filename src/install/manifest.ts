import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
export async function readManifest(home: string, nightly = false) {
  try {
    return JSON.parse(await readFile(path.join(home, ".uncamp", nightly ? "nightly" : "", "install-manifest.json"), "utf8"));
  } catch {
    return { hosts: [], created: [] };
  }
}
export async function writeManifest(home: string, manifest: any, nightly = false) {
  const file = path.join(home, ".uncamp", nightly ? "nightly" : "", "install-manifest.json");
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(manifest, null, 2) + "\n");
  return file;
}
