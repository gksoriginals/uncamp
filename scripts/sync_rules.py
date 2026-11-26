#!/usr/bin/env python3
"""Generate and check host rule surfaces from the canonical Trace policy."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- trace-rule:start v=2.0 -->"
END = "<!-- trace-rule:end -->"
BLOCK_RE = re.compile(r"<!-- trace-rule:start(?: v=[^>]*)? -->.*?<!-- trace-rule:end -->", re.S)
RULE_SOURCE = ROOT / "agent-rules/project-rule.md"
PROJECT_SURFACES = (Path("AGENTS.md"), Path("CLAUDE.md"), Path(".cursor/rules/trace.mdc"))
CURSOR_FRONTMATTER = (
    "---\n"
    "description: Trace session-end workload pointer.\n"
    "alwaysApply: true\n"
    "---\n\n"
)


def rule_block(rule: str | None = None) -> str:
    body = (rule if rule is not None else RULE_SOURCE.read_text(encoding="utf-8")).strip()
    return f"{START}\n{body}\n{END}"


def source_artifacts() -> dict[Path, str]:
    """Generated host rule sources; project-rule.md remains the sole policy source."""
    block = rule_block()
    return {
        Path("plugins/trace/hosts/rules-src/agents-plugin.md"): block + "\n",
        Path("plugins/trace/hosts/rules-src/project-cursor.mdc"): CURSOR_FRONTMATTER + block + "\n",
    }


def normalize_managed_blocks(text: str, block: str) -> str:
    """Replace the first Trace block and remove accidental duplicate blocks."""
    matches = list(BLOCK_RE.finditer(text))
    if not matches:
        body = text.rstrip()
        return (body + "\n\n" if body else "") + block + "\n"
    output = []
    cursor = 0
    inserted = False
    for match in matches:
        output.append(text[cursor:match.start()])
        if not inserted:
            output.append(block)
            inserted = True
        cursor = match.end()
    output.append(text[cursor:])
    result = "".join(output)
    return result.rstrip() + "\n"


def expected_project_text(path: Path, current: str, block: str) -> str:
    updated = normalize_managed_blocks(current, block)
    if path.suffix == ".mdc" and not updated.startswith("---\n"):
        updated = CURSOR_FRONTMATTER + updated
    return updated


def drifted_files() -> dict[Path, str]:
    block = rule_block()
    drift: dict[Path, str] = {}
    for relative, expected in source_artifacts().items():
        path = ROOT / relative
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            drift[relative] = "generated host rule differs from agent-rules/project-rule.md"
    for relative in PROJECT_SURFACES:
        path = ROOT / relative
        if not path.is_file():
            drift[relative] = "managed project rule surface is missing"
            continue
        current = path.read_text(encoding="utf-8")
        if current != expected_project_text(relative, current, block):
            drift[relative] = "managed Trace rule is stale or duplicated"
    return drift


def sync() -> None:
    block = rule_block()
    for relative, expected in source_artifacts().items():
        path = ROOT / relative
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
    for relative in PROJECT_SURFACES:
        path = ROOT / relative
        current = path.read_text(encoding="utf-8") if path.is_file() else ""
        expected = expected_project_text(relative, current, block)
        if current != expected:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift without changing files")
    args = parser.parse_args()
    if not args.check:
        sync()
    drift = drifted_files()
    for path, reason in sorted(drift.items()):
        print(f"{path}: {reason}", file=sys.stderr)
    return int(bool(drift))


if __name__ == "__main__":
    raise SystemExit(main())
