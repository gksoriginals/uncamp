export const SUPPORTED_HOSTS = ["codex", "claude", "cursor"] as const;
export type SupportedHost = (typeof SUPPORTED_HOSTS)[number];
export function validateHosts(hosts: string[]) {
  for (const h of hosts) if (!SUPPORTED_HOSTS.includes(h as SupportedHost)) throw new Error(`unsupported host: ${h}`);
  return hosts as SupportedHost[];
}
