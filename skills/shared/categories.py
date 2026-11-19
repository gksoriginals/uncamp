"""Per-project resource kinds for kind-scoped item memory (display + shared policy)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

CATEGORY_REL = Path(".trace") / "categories.json"

# Allowlisted SF Symbol names (must stay in sync with Swift CategoryRegistry).
ALLOWED_SYMBOLS = frozenset(
    {
        "internaldrive",
        "hammer",
        "arrow.triangle.branch",
        "shippingbox",
        "cpu",
        "doc.text",
        "puzzlepiece",
        "app",
        "checkmark.seal",
        "folder",
        "cylinder.split.1x2",
        "gearshape",
        "tray.full",
    }
)

SEED: list[dict[str, str]] = [
    {"id": "caches", "title": "Caches", "symbol": "internaldrive"},
    {"id": "builds", "title": "Builds", "symbol": "hammer"},
    {"id": "worktrees", "title": "Worktrees", "symbol": "arrow.triangle.branch"},
    {"id": "containers", "title": "Containers", "symbol": "shippingbox"},
    {"id": "models", "title": "Models", "symbol": "cpu"},
    {"id": "data", "title": "Project data", "symbol": "doc.text"},
    {"id": "skills", "title": "Skills", "symbol": "puzzlepiece"},
    {"id": "apps", "title": "Apps", "symbol": "app"},
    {"id": "tests", "title": "Tests", "symbol": "checkmark.seal"},
    {"id": "other", "title": "Other", "symbol": "folder"},
]


def kind_location(kind_id: str) -> str:
    """Stable location for a kind-scoped item_instruction (not a filesystem path)."""
    return f"category:{kind_id}"


def is_kind_location(location: str | None) -> bool:
    return bool(location) and str(location).startswith("category:")


def kind_id_from_location(location: str) -> str | None:
    if not is_kind_location(location):
        return None
    return location.split(":", 1)[1].strip() or None


def categories_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / CATEGORY_REL


def load_categories(project_root: Path | str) -> list[dict[str, str]]:
    path = categories_path(project_root)
    by_id = {row["id"]: dict(row) for row in SEED}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        for row in data.get("categories") or []:
            if not isinstance(row, dict):
                continue
            cid = str(row.get("id") or "").strip()
            title = str(row.get("title") or cid).strip()
            symbol = str(row.get("symbol") or "folder").strip()
            if not cid:
                continue
            if symbol not in ALLOWED_SYMBOLS:
                symbol = "folder"
            by_id[cid] = {"id": cid, "title": title or cid, "symbol": symbol}
    return sorted(by_id.values(), key=lambda r: r["id"])


def save_categories(project_root: Path | str, categories: list[dict[str, str]]) -> Path:
    path = categories_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = []
    for row in categories:
        cid = str(row.get("id") or "").strip()
        if not cid:
            continue
        symbol = str(row.get("symbol") or "folder")
        if symbol not in ALLOWED_SYMBOLS:
            symbol = "folder"
        cleaned.append(
            {
                "id": cid,
                "title": str(row.get("title") or cid).strip() or cid,
                "symbol": symbol,
            }
        )
    payload = {"schema_version": 1, "categories": cleaned}
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def ensure_seed(project_root: Path | str) -> list[dict[str, str]]:
    rows = load_categories(project_root)
    path = categories_path(project_root)
    if not path.is_file():
        save_categories(project_root, rows)
    return rows


def upsert_category(
    project_root: Path | str, *, kind_id: str, title: str | None = None, symbol: str = "folder"
) -> dict[str, str]:
    rows = load_categories(project_root)
    symbol = symbol if symbol in ALLOWED_SYMBOLS else "folder"
    found = None
    for row in rows:
        if row["id"] == kind_id:
            row["title"] = title or row["title"]
            row["symbol"] = symbol
            found = row
            break
    if found is None:
        found = {"id": kind_id, "title": title or kind_id, "symbol": symbol}
        rows.append(found)
    save_categories(project_root, rows)
    return found


def suggest_kind(name: str = "", path: str = "") -> str:
    text = f"{name} {path}".lower()
    rules: list[tuple[str, str]] = [
        (r"worktree|\.claude/worktrees", "worktrees"),
        (r"deriveddata|xcarchive|\.o\b|/products/|\btarget\b|\.next\b|dist/|/build/", "builds"),
        (r"node_modules|\.npm|_cache|caches?/|\.gradle", "caches"),
        (r"docker|container|compose", "containers"),
        (r"\.gguf|weights|models?/", "models"),
        (r"skill|hygienic-setup|session-end|memory-writer", "skills"),
        (r"\.app\b|/applications/", "apps"),
        (r"test|fixture|pytest|xcresult", "tests"),
        (r"\.csv|\.sqlite|dataset|data/", "data"),
    ]
    for pattern, kind in rules:
        if re.search(pattern, text):
            return kind
    return "other"


def normalize_action(action: str | None) -> str:
    return re.sub(r"\s+", " ", (action or "").strip().lower())
