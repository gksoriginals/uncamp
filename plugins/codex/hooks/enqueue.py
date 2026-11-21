#!/usr/bin/env python3
"""Stop / session-end hook. Append one queue line and exit.

Does not scan the tree, read credential files, or delete anything.
Session-end / full_pass drains via shared.hook_queue (rewrites other projects).
"""

from __future__ import annotations

import argparse
import json
import os
import select
import sys
import stat
import types
from datetime import datetime, timezone
from pathlib import Path

SAFE_KEYS = ("hook_event_name", "conversation_id", "session_id", "cwd", "event")


def _read_stdin() -> dict:
    if sys.stdin.isatty():
        return {}
    try:
        fd = sys.stdin.fileno()
        ready, _, _ = select.select([fd], [], [], 0.05)
        if not ready:
            return {}
        raw = os.read(fd, 8192)
        payload = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (OSError, ValueError, UnicodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {key: str(payload[key])[:512] for key in SAFE_KEYS if payload.get(key) not in (None, "")}


def _append(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NONBLOCK, 0o600)
    try:
        if stat.S_ISREG(os.fstat(fd).st_mode):
            os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def _package_roots(here: Path) -> list[Path]:
    home = Path.home()
    roots: list[Path] = [
        here.parents[1] / "shared",
        here.parents[2] / "shared",
        here.parents[1] / "trace-shared",
        here.parents[2] / "trace-shared",
        here.parents[1] / "skills" / "trace-shared",
        home / ".cursor" / "skills" / "trace-shared",
        home / ".agents" / "skills" / "trace-shared",
        home / ".claude" / "skills" / "trace-shared",
        home / ".gemini" / "antigravity" / "skills" / "trace-shared",
    ]
    src = home / ".trace" / "skills_source.txt"
    if src.is_file():
        try:
            recorded = Path(src.read_text(encoding="utf-8").strip()).expanduser()
            if recorded.is_dir():
                roots.append(recorded / "shared")
                roots.append(recorded.parent / "skills" / "shared")
        except OSError:
            pass
    return roots


def _version_score(root: Path) -> int:
    score = 0
    if (root / "coverage_ledger.py").is_file():
        score += 100_000
    if (root / "approvals.py").is_file():
        score += 10_000
    ver = root / "VERSION"
    if ver.is_file():
        try:
            parts = [int(p) for p in ver.read_text(encoding="utf-8").strip().split(".")[:3]]
            while len(parts) < 3:
                parts.append(0)
            score += parts[0] * 1_000_000 + parts[1] * 1_000 + parts[2]
        except ValueError:
            pass
    return score


def _load_shared(here: Path) -> Path | None:
    """Prefer the newest shared copy that has coverage_ledger (avoid stale host installs)."""
    ranked = sorted(
        (
            (_version_score(root), str(root), root)
            for root in _package_roots(here)
            if (root / "project_root.py").is_file() or (root / "hook_queue.py").is_file()
        ),
        reverse=True,
    )
    if not ranked:
        return None
    root = ranked[0][2]
    pkg = types.ModuleType("shared")
    pkg.__path__ = [str(root)]
    sys.modules["shared"] = pkg
    return root


def _resolve_project(cwd: Path, here: Path) -> Path:
    if _load_shared(here) is not None:
        from shared.project_root import trace_project_root  # noqa: E402

        return trace_project_root(cwd)
    return cwd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enqueue a Trace hook event")
    parser.add_argument("--event", default="stop")
    parser.add_argument("--host", default=os.environ.get("TRACE_HOST", "unknown"))
    parser.add_argument(
        "--drain",
        action="store_true",
        help="Drain this project's cues via shared.hook_queue (rewrites other projects)",
    )
    args = parser.parse_args(argv)

    home = Path(os.environ.get("TRACE_HOME", str(Path.home() / ".trace"))).expanduser()
    cwd = Path(os.environ.get("TRACE_PROJECT", Path.cwd())).expanduser()
    here = Path(__file__).resolve()
    shared_root = _load_shared(here)
    project = _resolve_project(cwd, here)

    if args.drain:
        if shared_root is not None:
            from shared.hook_queue import drain_hooks  # noqa: E402

            rows = drain_hooks(project, home=home)
            print(json.dumps(rows))
            return 0
        print("[]")
        return 0

    if (project / ".trace" / "opt-out").is_file():
        return 0

    if not (project / ".trace").is_dir():
        return 0

    meta = _read_stdin()
    record = {
        "schema_version": 1,
        "kind": "hook",
        "event": args.event,
        "host": args.host,
        "project": str(project),
        "enqueued_at": datetime.now(timezone.utc).isoformat(),
        "meta": meta,
        "note": "drain in the app or the next session; do not clean up in the hook",
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    for queue in (home / "hook-queue.jsonl", project / ".trace" / "hook-queue.jsonl"):
        try:
            _append(queue, line)
        except OSError:
            continue

    if shared_root is not None:
        try:
            from shared.coverage_ledger import record_cue  # noqa: E402

            record_cue(
                project,
                session_id=str(meta.get("session_id") or meta.get("conversation_id") or ""),
                host=args.host,
                event=args.event,
                enqueued_at=record["enqueued_at"],
                meta=meta,
            )
        except Exception as exc:
            try:
                from shared.diagnostics import append_diagnostic  # noqa: E402

                append_diagnostic(
                    project,
                    f"coverage_ledger.record_cue failed via {shared_root}: {exc!r}",
                )
            except Exception:
                pass
    else:
        try:
            diag = project / ".trace" / "diagnostics.log"
            diag.parent.mkdir(parents=True, exist_ok=True)
            with diag.open("a", encoding="utf-8") as handle:
                handle.write(f"{record['enqueued_at']} shared package not found for enqueue\n")
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
