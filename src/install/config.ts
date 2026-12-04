import { copyFile, access } from "node:fs/promises";

/** Copy a host config file next to itself before uncamp edits it. Returns the backup path, if the file existed. */
export async function backupBeforeEdit(file: string) {
  try {
    await access(file);
  } catch {
    return undefined;
  }
  const backup = `${file}.uncamp-backup-${Date.now()}`;
  await copyFile(file, backup);
  return backup;
}
