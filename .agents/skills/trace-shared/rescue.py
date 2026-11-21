"""Rescue-before-remove: copy unique/valuable files aside before Trash (ADR-0053).

Does not restore from macOS Trash (ADR-0026). Emptying Trash remains the user's job.
Rescued copies live under `.trace/rescue/` so later cleanup never treats them as
project-work storage.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .safety import fingerprint, is_trace_state


class RescueError(ValueError):
    pass


def rescue_dir(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "rescue"


def plan_rescue(
    project_root: Path | str,
    paths: list[Path | str],
) -> dict[str, Any]:
    """List what would be copied aside. Never moves or Trashes."""
    root = Path(project_root).expanduser().resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    items: list[dict[str, Any]] = []
    for raw in paths:
        src = Path(raw).expanduser()
        if not src.is_absolute():
            src = (root / src).resolve()
        else:
            try:
                src = src.resolve()
            except OSError:
                pass
        if is_trace_state(src):
            items.append({"path": str(src), "ok": False, "reason": "trace-state"})
            continue
        if not src.exists():
            items.append({"path": str(src), "ok": False, "reason": "missing"})
            continue
        try:
            rel = src.relative_to(root)
        except ValueError:
            items.append({"path": str(src), "ok": False, "reason": "outside-project"})
            continue
        dest = rescue_dir(root) / stamp / rel
        items.append(
            {
                "path": str(src),
                "ok": True,
                "fingerprint": fingerprint(src),
                "rescue_to": str(dest),
            }
        )
    return {
        "schema_version": 1,
        "kind": "rescue_plan",
        "project_root": str(root),
        "stamp": stamp,
        "items": items,
        "note": "Copy aside before Trash when files may be unique. Not macOS Trash restore.",
    }


def rescue_paths(
    project_root: Path | str,
    paths: list[Path | str],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    plan = plan_rescue(project_root, paths)
    if dry_run:
        return {**plan, "enacted": False}
    root = Path(plan["project_root"])
    rescued: list[dict[str, Any]] = []
    for item in plan["items"]:
        if not item.get("ok"):
            rescued.append(item)
            continue
        src = Path(item["path"])
        dest = Path(item["rescue_to"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            rescued.append({**item, "ok": False, "reason": "rescue-destination-exists"})
            continue
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
        rescued.append({**item, "rescued": True, "rescue_fingerprint": fingerprint(dest)})
    manifest = rescue_dir(root) / plan["stamp"] / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    body = {
        **plan,
        "enacted": True,
        "items": rescued,
        "manifest": str(manifest),
    }
    manifest.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return body
