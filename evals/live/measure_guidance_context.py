"""Compare full Item/Actions JSON with selective Trace MCP guidance payloads.

Run with `uv run --with 'mcp==2.3.0' --python 3.15 python
evals/live/measure_guidance_context.py`.
Byte counts describe serialized payloads, not tokenizer or host accounting.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "cli"))

from mcp import Client, StdioServerParameters
from trace_runtime.guidance import get_project_guidance, record_project_guidance
from trace_runtime.memory import current_items, read_events
from trace_runtime.project_root import default_index_path, upsert_project


def main() -> int:
    cache = Path.home() / "Library/Caches/trace-live-evals"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="trace-context-eval-", dir=cache) as temp:
        base = Path(temp)
        root = base / "project"
        (root / ".trace").mkdir(parents=True)
        trace_home = base / "trace-home"
        trace_home.mkdir()
        old = os.environ.get("TRACE_HOME")
        os.environ["TRACE_HOME"] = str(trace_home)
        try:
            (root / ".trace/preferences.json").write_text(
                '{"schema_version":1,"configured":true,"mode":"default"}\n', encoding="utf-8")
            upsert_project(default_index_path(), project_id="context-eval", memory_dir=root / ".trace/memory",
                           display_name="Context eval", roots=[str(root)])
            for index in range(50):
                name = "Vite watchers" if index == 0 else f"Unrelated generated resource {index}"
                ident = "vite-watchers" if index == 0 else f"unrelated-{index}"
                recs = ([{"situation":"Native Vite server on macOS", "recommendation":"Use native file events.",
                          "scope":"The fixture dashboard.", "conditions":["Process runs on the host."],
                          "rechecks":["Confirm it is outside Docker."],
                          "evidence":"The native process runs outside Docker.", "sources":["vite.config.ts"]}]
                        if index == 0 else
                        [{"situation":f"When resource {index} is no longer consumed", "recommendation":f"Review generated resource {index} for its documented lifecycle.",
                          "scope":f"Fixture resource {index}.", "conditions":["A relevant task has completed."],
                          "rechecks":["Confirm there are no active consumers."],
                          "evidence":"The fixture represents generated project output.", "sources":[f"resource-{index}"]}])
                record_project_guidance(project_path=root,
                    item={"id":ident,"name":name,"kind":"fixture resource","location":str(root / f"resource-{index}")},
                    recommendations=recs,claim="verified",agent="eval",session_id="context-size")

            current = current_items(read_events(root / ".trace/memory"), project_root=root)
            full_json = json.dumps(current, ensure_ascii=False, indent=2).encode()
            # The agent reads the catalogue, picks the items whose situations
            # bear on its task (here: Vite), then fetches only those in full.
            catalogue = get_project_guidance(root)
            chosen = [row["id"] for row in catalogue["catalogue"]
                      if any("vite" in situation.casefold() for situation in row["situations"])]
            selected = get_project_guidance(root, item_ids=chosen)
            selective_json = (json.dumps(catalogue, ensure_ascii=False, separators=(",", ":"))
                              + json.dumps(selected, ensure_ascii=False, separators=(",", ":"))).encode()

            async def fetch_tools() -> list[dict]:
                params = StdioServerParameters(command=sys.executable,
                    args=["-m", "trace_runtime.mcp_server"],
                    env={"TRACE_HOME":str(trace_home),"PYTHONPATH":str(REPO / "cli")})
                async with Client(params) as client:
                    tools = await client.list_tools()
                    return [tool.model_dump(mode="json") for tool in tools.tools]
            tools = asyncio.run(fetch_tools())
            definitions_json = json.dumps(tools, ensure_ascii=False, separators=(",", ":")).encode()
            combined = len(definitions_json) + len(selective_json)
            report = {
                "dataset_items": len(current),
                "matching_resources": len(selected["items"]),
                "full_items_json_bytes": len(full_json),
                "all_mcp_tool_definitions_bytes": len(definitions_json),
                "selective_guidance_response_bytes": len(selective_json),
                "mcp_definitions_plus_response_bytes": combined,
                "combined_over_full_json_reduction_percent": round((1 - combined / len(full_json)) * 100, 1),
                "interpretation": "Serialized bytes only; host tokenization, hidden prompts, and actual delivered context are not observable here.",
            }
            print(json.dumps(report, indent=2))
            return 0
        finally:
            if old is None: os.environ.pop("TRACE_HOME", None)
            else: os.environ["TRACE_HOME"] = old


if __name__ == "__main__":
    raise SystemExit(main())
