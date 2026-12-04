"""Clone the pinned projects and install their dependencies once, into a cache that survives /tmp wipes.

Cache: $UNCAMP_E2E_CACHE or ~/Library/Caches/uncamp-e2e. Run: python3 evals/e2e/prepare.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("UNCAMP_E2E_CACHE", Path.home() / "Library/Caches/uncamp-e2e"))


def sh(*args, cwd=None, env=None):
    subprocess.run(list(args), cwd=cwd, env=env, check=True, stdout=subprocess.DEVNULL)


def prepare(name: str, spec: dict) -> Path:
    target = CACHE / "projects" / name
    stamp = target / ".git" / "e2e-ready"
    if stamp.exists() and stamp.read_text().strip() == spec["commit"]:
        return target
    if target.exists():
        shutil.rmtree(target)
    clone = CACHE / "clones" / name
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        sh("git", "init", "-q", str(clone))
        sh("git", "-C", str(clone), "remote", "add", "origin", spec["repo"])
    sh("git", "-C", str(clone), "fetch", "-q", "--depth", "1", "origin", spec["commit"])
    sh("git", "-C", str(clone), "checkout", "-q", "--force", spec["commit"])
    source = clone / spec.get("subdir", "")
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
    if (target / "_gitignore").exists():  # create-vite renames this on scaffold
        (target / "_gitignore").rename(target / ".gitignore")
    for src, dst in spec.get("copy", []):
        shutil.copy(target / src, target / dst)
    sh("git", "init", "-q", str(target))
    if spec["kind"] == "node":
        (target / ".gitignore").open("a").write("\nnode_modules\n")
        if (target / "pnpm-lock.yaml").exists():  # use the project's own package manager
            # pnpm exits 1 when it skips optional build scripts (esbuild for the test runner); check the result instead.
            subprocess.run(["pnpm", "install", "--frozen-lockfile", "--store-dir", str(CACHE / "pnpm-store")],
                           cwd=target, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if not (target / "node_modules" / "express").exists():
                raise SystemExit(f"{name}: pnpm install failed")
        else:
            sh("npm", "install", "--no-audit", "--no-fund", "--loglevel=error", cwd=target,
               env={**os.environ, "npm_config_cache": str(CACHE / "npm")})
    else:
        venv = CACHE / "venvs" / name
        if not venv.exists():
            sh(sys.executable, "-m", "venv", str(venv))
            sh(str(venv / "bin/pip"), "install", "-q", "-r", str(target / "requirements.txt"))
        (target / ".venv").symlink_to(venv)
        (target / ".git" / "info").mkdir(parents=True, exist_ok=True)
        (target / ".git" / "info" / "exclude").open("a").write(".venv\n")
    sh("git", "-C", str(target), "add", "-A")
    sh("git", "-C", str(target), "-c", "user.name=dev", "-c", "user.email=dev@example.com",
       "commit", "-qm", f"Import {spec['repo']} at {spec['commit'][:12]}")
    stamp.write_text(spec["commit"])
    return target


def main():
    projects = json.loads((HERE / "projects.json").read_text())
    for name, spec in projects.items():
        print(name, prepare(name, spec))


if __name__ == "__main__":
    main()
