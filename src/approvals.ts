import path from "node:path";
import { currentItems, defaultMemoryDir, readEvents } from "./memory.js";
import { fingerprint } from "./trash.js";

/** Normalize an approval record and reject incomplete path or fingerprint pairs. */
export function normalizeApproval(entry: any) {
  if (!entry || typeof entry !== "object") return undefined;
  const target = entry.path || entry.location;
  const expected = entry.fingerprint || entry.expected_fingerprint;
  if (typeof target !== "string" || !target.trim()) return undefined;
  if (typeof expected !== "string" || !expected.trim()) return undefined;
  return { path: target, fingerprint: expected };
}

/** Extract normalized approvals from a memory event. */
export function approvalsFromEvent(event: any) {
  const raw = event?.approvals ?? event?.what?.approvals;
  return Array.isArray(raw) ? raw.map(normalizeApproval).filter(Boolean) : [];
}

/** Load unique approvals attached to current project memory entries. */
export async function loadProjectApprovals(projectRoot: string) {
  const root = path.resolve(projectRoot);
  const events = await readEvents(defaultMemoryDir(root));
  const byId = new Map(events.filter((event) => event.event_id).map((event) => [event.event_id, event]));
  const items = await currentItems(events, root);
  const seen = new Set<string>();
  const approvals: any[] = [];

  for (const item of items) {
    for (const approval of approvalsFromEvent(byId.get(item.event_id))) {
      const key = `${approval!.path}\0${approval!.fingerprint}`;
      if (seen.has(key)) continue;
      seen.add(key);
      approvals.push(approval);
    }
  }
  return approvals;
}

/** Check whether an exact target fingerprint has an approval. */
export async function exactItemApproved(target: string, approvals: any[], expected?: string) {
  const actual = expected ?? (await fingerprint(target));
  return approvals.some((approval) => {
    const row = normalizeApproval(approval);
    return row && path.resolve(row.path) === path.resolve(target) && row.fingerprint === actual;
  });
}
