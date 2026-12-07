export function resolveReleaseMode(input: {
  event: string;
  version: string;
  lockVersion: string;
  rootLockVersion: string;
  tag?: string;
  prerelease?: string;
  draft?: string;
  manualPublish?: string;
  release?: { tag_name: string; draft: boolean; prerelease: boolean };
}): { dryRun: boolean };
