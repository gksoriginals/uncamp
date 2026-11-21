"""Decide-later markdown companion; JSON is canonical for tooling."""

from __future__ import annotations

import json
from pathlib import Path

from .io import atomic_write_text
from .queue import validate_queue_item, write_queue, load_queue


def default_queue_md_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser().resolve() / ".trace" / "decide-later.md"


def write_queue_markdown(path: Path | str, items: list[dict]) -> list[dict]:
    """Human-readable summary only. Does not round-trip complex fields through YAML."""
    validated = [validate_queue_item(dict(item)) for item in items]
    path = Path(path).expanduser()
    body_lines = [
        "---",
        "schema_version: 1",
        "canonical: decide-later.json",
        "---",
        "",
        "# Decide later (deferred answers)",
        "",
        "Prefer asking in the coding agent. This file is a thin mirror of `decide-later.json`.",
        "",
    ]
    for item in validated:
        body_lines.append(f"## {item['id']} ({item['status']})")
        body_lines.append(f"- action: {item['action']}")
        body_lines.append(f"- why: {item['why_doubtful']}")
        body_lines.append(f"- would resolve: {item['would_resolve']}")
        if item.get("bytes") is not None:
            body_lines.append(f"- bytes: {item['bytes']}")
        body_lines.append("")
    atomic_write_text(path, "\n".join(body_lines).rstrip() + "\n")
    return validated


def load_queue_markdown(path: Path | str) -> list[dict]:
    path = Path(path).expanduser()
    if path.suffix == ".json":
        return load_queue(path)
    sibling = path.with_suffix(".json")
    if sibling.is_file():
        return load_queue(sibling)
    if not path.is_file():
        return []
    from .frontmatter import load_frontmatter

    meta, _body = load_frontmatter(path.read_text(encoding="utf-8"))
    items = meta.get("items") or []
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except json.JSONDecodeError:
            items = []
    return [validate_queue_item(dict(item)) for item in items]


def write_both(project_root: Path | str, items: list[dict]) -> list[dict]:
    """Write json (canonical) then markdown summary."""
    root = Path(project_root).expanduser().resolve() / ".trace"
    validated = write_queue(root / "decide-later.json", items)
    write_queue_markdown(root / "decide-later.md", validated)
    return validated
