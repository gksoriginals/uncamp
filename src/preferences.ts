import { readFile } from "node:fs/promises";
import path from "node:path";
import { atomicWriteText, canonicalPath, statePath, withFileLock } from "./core.js";
export type Preferences = {
  configured: boolean;
  agents: string[];
  suppressed_items: { location: string; what_id?: string | null }[];
};
export const preferencesPath = (root: string) => path.join(root, ".uncamp", "preferences.json");
export async function loadPreferences(root: string): Promise<Preferences> {
  try {
    const d = JSON.parse(await readFile(await statePath(root, "preferences.json"), "utf8"));
    return { configured: d.configured === true, agents: d.agents ?? [], suppressed_items: d.suppressed_items ?? [] };
  } catch (e: any) {
    if (e.code !== "ENOENT") throw e;
    return { configured: false, agents: [], suppressed_items: [] };
  }
}
export async function writePreferences(
  root: string,
  updates: { configured?: boolean; agents?: string[]; suppressedItems?: Preferences["suppressed_items"] },
) {
  const file = await statePath(root, "preferences.json");
  await statePath(root, "preferences.json.lock");
  return withFileLock(file, async () => {
    const old = await loadPreferences(root);
    await atomicWriteText(
      file,
      JSON.stringify(
        {
          configured: updates.configured ?? old.configured,
          agents: updates.agents ?? old.agents,
          suppressed_items: updates.suppressedItems ?? old.suppressed_items,
        },
        null,
        2,
      ) + "\n",
    );
    return file;
  });
}
export async function isSuppressed(root: string | undefined, input: { location?: string; whatId?: string }) {
  if (!root) return false;
  return (await loadPreferences(root)).suppressed_items.some((x) => {
    if (input.whatId && x.what_id === input.whatId) return true;
    if (!input.location) return false;
    const location = canonicalPath(x.location),
      target = canonicalPath(input.location);
    // An id-scoped suppression must also protect its exact path during file actions.
    return target === location || (!x.what_id && target.startsWith(location + path.sep));
  });
}
