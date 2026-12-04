import { copyFile, access, mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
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
export async function editJsonConfig(file: string, update: (data: any) => any) {
  let data: any = {};
  try {
    data = JSON.parse(await readFile(file, "utf8"));
  } catch {}
  const next = update(data);
  if (JSON.stringify(next) === JSON.stringify(data)) return next;
  await backupBeforeEdit(file);
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(next, null, 2) + "\n");
  return next;
}
export function replaceTomlSections(text: string, sections: string[]) {
  for (const header of sections) {
    const escaped = header.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replace(new RegExp(`(?:^|\\n)\\[${escaped}\\]\\n(?:(?!\\[)[^\\n]*(?:\\n|$))*`, "g"), "\n");
  }
  return text.trimEnd() + "\n";
}
