const stableVersion = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;

export function resolveReleaseMode({
  event,
  version,
  lockVersion,
  rootLockVersion,
  tag,
  prerelease,
  draft,
  manualPublish = "false",
  release,
}) {
  if (lockVersion !== version || rootLockVersion !== version) {
    throw new Error("package.json and package-lock.json versions must match");
  }
  if (!stableVersion.test(version)) throw new Error("Only stable semver package versions can be published");

  if (event === "workflow_dispatch") {
    if (manualPublish !== "true") return { dryRun: true };
    if (tag !== `v${version}`) throw new Error(`Manual publish requires release tag v${version}`);
    if (!release || release.tag_name !== tag || release.draft !== false || release.prerelease !== false) {
      throw new Error("Manual publish requires an existing published, stable GitHub release for the exact tag");
    }
    return { dryRun: false };
  }

  if (event !== "release") throw new Error("Publishing requires a published GitHub release");
  if (tag !== `v${version}`) throw new Error(`Release tag must be v${version}`);
  if (prerelease !== "false" || draft !== "false") {
    throw new Error("Only published stable releases are eligible; drafts and prereleases are not published");
  }
  return { dryRun: false };
}
