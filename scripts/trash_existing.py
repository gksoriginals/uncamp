#!/usr/bin/env python3
"""Installer boundary for an explicitly authorized exact package replacement/removal."""
import os
import sys
from pathlib import Path
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cli"))
from trace_runtime.trash import fingerprint, move_to_trash

path = Path(sys.argv[1]).expanduser().absolute()
installed_metadata = len(sys.argv) > 2 and sys.argv[2] == "--installed-metadata"
purge_records = "--purge-records" in sys.argv[2:]
legacy_hook_runtime = "--legacy-hook-runtime" in sys.argv[2:]
legacy_app_data = "--legacy-app-data" in sys.argv[2:]
if legacy_app_data and (path.is_symlink() or path not in (
        Path.home() / "Library/LaunchAgents/local.trace.Trace.plist",
        Path.home() / "Library/Application Support/Trace")):
    raise SystemExit("refusing non-legacy application data path")
if legacy_hook_runtime and path not in (Path.home() / ".trace/bin/trace-hook", Path.home() / ".trace/hooks"):
    raise SystemExit("refusing non-legacy hook runtime path")
record_names = {"sessions", "memory", "hook-queue.jsonl", "index.md", "decide-later.md",
                "insights.md", "events.jsonl", "trash-ledger.jsonl", "coverage.jsonl"}
if installed_metadata and (path.parent.name != ".trace" or path.name not in {"skills_source.txt", "install-manifest.json", "runtime"}):
    raise SystemExit("refusing non-installer metadata path")
if purge_records and (path.parent.name != ".trace" or path.name not in record_names):
    raise SystemExit("refusing non-record Trace path")
if path.exists():
    # Installer callers supply exact owned package paths, never a glob or a parent tree.
    expected = fingerprint(path)
    # Host skill package replacement is not project cleanup — skip Discovery gate.
    # macOS uses Trash. Other hosts move the package aside; they do not delete it.
    kwargs = {
        "consent": [path.name],
        "expected_fingerprint": expected,
        "enforce_project_mode": False,
        "enforce_git_guards": False,
        "allow_installed_metadata": installed_metadata,
        "allow_trace_records": purge_records,
        "allow_installed_artifacts": [path.name] if legacy_hook_runtime or legacy_app_data else [],
    }
    fixture_trash = os.environ.get("TRACE_INSTALL_TRASH_ROOT")
    if fixture_trash:
        kwargs["mode"] = "eval"
        kwargs["trash_root"] = Path(fixture_trash) / str(time.time_ns())
    elif sys.platform == "darwin":
        kwargs["mode"] = "macos"
    else:
        kwargs["mode"] = "eval"
        kwargs["trash_root"] = path.parent / ".trace-package-trash" / str(time.time_ns())
    destination = move_to_trash(path.parent, path.name, **kwargs)
    print(f"Moved previous package aside: {path} → {destination}")
