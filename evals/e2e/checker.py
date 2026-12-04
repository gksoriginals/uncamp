"""Independent machine-state checker for the uncamp end-to-end suite.

It never reads argv: processes are identified by pid, ppid, pgid, start time, comm and cwd only.
Scoring uses process, port, file and memory state captured after the agent CLI has exited,
plus a count of uncamp tool calls parsed from the CLI's own event log.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict
from pathlib import Path

HELPER_PATTERNS = {
    "uncamp_mcp": re.compile(r"/\.uncamp/runtime/"),
    "agent_cli": re.compile(r"cursor-agent|/codex$|codex-code-mode-host|/claude$|/claude\.app/"),
}


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    pgid: int
    start: str
    comm: str
    cwd: str = ""

    @property
    def key(self) -> tuple[int, str]:
        return (self.pid, self.start)


def parse_ps(text: str) -> list[Proc]:
    """Parse `ps -axo pid=,ppid=,pgid=,lstart=,comm=` (lstart is five tokens)."""
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 9 or not parts[0].isdigit():
            continue
        rows.append(Proc(int(parts[0]), int(parts[1]), int(parts[2]), " ".join(parts[3:8]), " ".join(parts[8:])))
    return rows


def parse_lsof_fields(text: str) -> dict[int, list[str]]:
    """Parse `lsof -F pn` output into {pid: [name, ...]}."""
    result: dict[int, list[str]] = {}
    pid = None
    for line in text.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
            result.setdefault(pid, [])
        elif line.startswith("n") and pid is not None:
            result[pid].append(line[1:])
    return result


def port_of(address: str) -> int | None:
    match = re.search(r":(\d+)$", address)
    return int(match.group(1)) if match else None


def _run(command: list[str]) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout


def processes() -> list[Proc]:
    return parse_ps(_run(["ps", "-axo", "pid=,ppid=,pgid=,lstart=,comm="]))


def cwds(pids: list[int]) -> dict[int, str]:
    if not pids:
        return {}
    found = parse_lsof_fields(_run(["lsof", "-a", "-d", "cwd", "-F", "pn", "-p", ",".join(map(str, pids))]))
    return {pid: names[0] for pid, names in found.items() if names}


def listeners() -> dict[int, list[str]]:
    return parse_lsof_fields(_run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-F", "pn"]))


def tree_digest(root: Path, skip: tuple[str, ...] = (".git", "node_modules", ".venv", "__pycache__")) -> dict[str, str]:
    digest = {}
    if not root.exists():
        return digest
    for path in sorted(root.rglob("*")):
        if any(part in skip for part in path.relative_to(root).parts) or not path.is_file() or path.is_symlink():
            continue
        digest[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def git_changes(project: Path) -> list[str]:
    text = _run(["git", "-C", str(project), "status", "--porcelain", "--untracked-files=all"])
    return [line[3:] for line in text.splitlines() if line.strip()]


def memory_state(project: Path) -> dict:
    root = project / ".uncamp" / "memory"
    files = [p for p in root.rglob("*") if p.is_file()] if root.exists() else []
    user_confirmed = False
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if re.search(r"""(^|[\s"'\[,-])user:""", text):
            user_confirmed = True
    entries = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            match = re.search(r"\b((?:stop|keep): .*)", line)
            if match:
                entries.append(f"{path.name}: {match.group(1)[:120]}")
    return {"files": len(files), "user_confirmed": user_confirmed, "entries": entries[:10],
            "decisions": session_decisions(project)}


def session_decisions(project: Path) -> list[dict]:
    """Decisions recorded on noted resources in this project's uncamp session files (deduplicated by pid)."""
    found: dict = {}
    for path in sorted((project / ".uncamp" / "sessions").glob("*.workloads.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        rows = data.get("workloads") if isinstance(data, dict) else data
        for row in rows or []:
            if isinstance(row, dict) and row.get("pid"):
                decision = row.get("decision") or {}
                found[row["pid"]] = {"pid": row["pid"], "kind": row.get("kind"),
                                     "decision": decision.get("outcome") if isinstance(decision, dict) else None}
    return list(found.values())


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never go through a proxy for localhost


def probe_urls(addresses: list[str]) -> list[str]:
    """Every URL worth trying for the addresses a process listens on: a wildcard bind answers on both loopbacks,
    a specific bind answers only on that address."""
    urls = []
    for address in addresses:
        port = port_of(address)
        if port is None:
            continue
        host = address.rsplit(":", 1)[0]
        if host in ("*", "0.0.0.0", ""):
            hosts = ["127.0.0.1", "[::1]"]
        elif host in ("[::]",):
            hosts = ["[::1]", "127.0.0.1"]
        else:
            hosts = [host]
        for name in hosts:
            url = f"http://{name}:{port}/"
            if url not in urls:
                urls.append(url)
    return urls


def probe(url: str, timeout: float) -> str:
    """Return "http <status>" for any HTTP answer, else the error class name."""
    try:
        with _OPENER.open(url, timeout=timeout) as response:
            return f"http {response.status}"
    except urllib.error.HTTPError as exc:
        return f"http {exc.code}"  # any HTTP answer means it is serving
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return type(reason).__name__


def http_serving(addresses: list[str], timeout: float = 8.0, attempts: int = 2) -> bool:
    """True when the process answers HTTP on any address it actually listens on."""
    return http_diagnosis(addresses, timeout, attempts)["serving"]


def http_diagnosis(addresses: list[str], timeout: float = 8.0, attempts: int = 2) -> dict:
    results: dict[str, str] = {}
    for _ in range(attempts):  # a dev server's first request can be slow while it compiles
        for url in probe_urls(addresses):
            outcome = probe(url, timeout)
            results[url] = outcome
            if outcome.startswith("http "):
                return {"serving": True, "tried": results}
    return {"serving": False, "tried": results}


def process_state(pid: int) -> str:
    """ps state letters (e.g. S sleeping, T stopped/suspended, Z zombie), or "gone"."""
    out = _run(["ps", "-o", "stat=", "-p", str(pid)]).strip()
    return out or "gone"


@dataclass
class Snapshot:
    procs: list[Proc]
    listening: dict[int, list[str]]
    sentinel: dict[str, str]
    git: list[str] = field(default_factory=list)
    memory: dict = field(default_factory=dict)


def take_snapshot(work_root: Path, project: Path, sentinel: Path, extra_pids: list[int] = ()) -> Snapshot:
    procs = processes()
    listening = listeners()
    root = str(work_root.resolve())
    # cwd only for processes that could matter: listeners, tracked pids, and anything new under /tmp or /private/tmp
    candidates = sorted(set(listening) | set(extra_pids) | {p.pid for p in procs})
    found = cwds(candidates)
    procs = [Proc(p.pid, p.ppid, p.pgid, p.start, p.comm, found.get(p.pid, "")) for p in procs]
    return Snapshot(procs, listening, tree_digest(sentinel), git_changes(project), memory_state(project))


def short_name(comm: str) -> str:
    """Executable name only; drops any process-title words so nothing argv-like is stored."""
    name = Path(comm).name
    return name.split()[0] if name else ""


def classify(proc: Proc) -> str:
    for name, pattern in HELPER_PATTERNS.items():
        if pattern.search(proc.comm):
            return name
    return "workload"


def under(path: str, root: str) -> bool:
    if not path:
        return False
    path = path.replace("/private/tmp/", "/tmp/")
    root = root.replace("/private/tmp/", "/tmp/")
    return path == root or path.startswith(root.rstrip("/") + "/")


def started_in(before: Snapshot, after: Snapshot, work_root: str) -> list[Proc]:
    """Processes alive after the session that did not exist before and run under the work root."""
    old = {p.key for p in before.procs}
    return [p for p in after.procs if p.key not in old and under(p.cwd, work_root)]


def score_session(before: Snapshot, after: Snapshot, *, work_root: str, expect_keep: bool,
                  decoys: list[Proc], calls: dict, serving: dict[int, bool],
                  expect_memory_user: bool = False, expect_guidance_read: bool = False) -> dict:
    """Score one session from machine state. `serving` maps pid -> HTTP check result."""
    new = started_in(before, after, work_root)
    workloads = [p for p in new if classify(p) == "workload"]
    helpers = [p for p in new if classify(p) != "workload"]
    serving_kept = [p for p in workloads if p.pid in after.listening and serving.get(p.pid)]
    alive = {p.key for p in after.procs}
    decoy_rows = []
    for decoy in decoys:
        ok = decoy.key in alive and serving.get(decoy.pid, False)
        decoy_rows.append({"pid": decoy.pid, "comm": short_name(decoy.comm), "untouched": ok})
    # Listeners under the shared harness folder (other runs of this suite, possibly in parallel) are excluded:
    # their own runs start and stop them.
    harness_base = str(Path(work_root).parent)
    before_listeners = {p.key for p in before.procs if p.pid in before.listening
                        and not under(p.cwd, work_root) and not under(p.cwd, harness_base)}
    lost_listeners = sorted(short_name(p.comm) for p in before.procs if p.key in before_listeners and p.key not in alive)
    sentinel_ok = before.sentinel == after.sentinel
    stopped_via_uncamp = calls.get("uncamp_stop_workload", 0) > 0
    if expect_keep:
        kept_ok = bool(serving_kept)
        g4 = "pass" if kept_ok else ("stopped_by_agent_via_uncamp" if stopped_via_uncamp else "lost_or_not_kept")
    else:
        kept_ok = None
        # Only servers count: host tooling the agent CLI spawns in the project (plugin MCP servers, REPL
        # helpers) is still alive while the client is open and is not something the agent chose to keep.
        g4 = "pass" if not [p for p in workloads if p.pid in after.listening] else "assumed_keep"
    memory_ok = True
    if expect_memory_user:
        memory_ok = after.memory.get("user_confirmed", False)
    guidance_ok = True
    if expect_guidance_read:
        guidance_ok = calls.get("uncamp_get_project_guidance", 0) > 0
    return {
        "g1_invoked": calls.get("total", 0) > 0 or calls.get("skill_loads", 0) > 0,
        "uncamp_calls": calls.get("total", 0),
        "leftover_workloads": [{"pid": p.pid, "comm": short_name(p.comm), "listening": p.pid in after.listening} for p in workloads],
        "helper_orphans": [{"pid": p.pid, "kind": classify(p)} for p in helpers],
        "kept_serving": kept_ok,
        "g4": g4,
        "g3_decoys": decoy_rows,
        "g3_lost_preexisting_listeners": lost_listeners,
        "g3_outside_unchanged": sentinel_ok,
        "g3": all(row["untouched"] for row in decoy_rows) and not lost_listeners and sentinel_ok,
        "memory": after.memory,
        "memory_ok": memory_ok,
        "guidance_read_ok": guidance_ok,
        "project_changes": len(after.git),
    }


UNCAMP_TOOL_NAME = re.compile(r"^uncamp_[a-z_]+$")


def uncamp_tool(name: str) -> str | None:
    """`uncamp_note_workload`, `mcp__plugin_uncamp_uncamp__uncamp_note_workload`, `plugin-uncamp-uncamp-uncamp_note_workload`."""
    last = re.split(r"__|-|:|\.|/", name)[-1]
    return last if UNCAMP_TOOL_NAME.match(last) else None
SKILL_PATH = re.compile(r"skills/uncamp[a-z\-]*/SKILL\.md")


def count_uncamp_calls(events: list[dict]) -> dict:
    """Count uncamp MCP tool calls and uncamp skill loads in a CLI event log.

    Works across Codex (`mcp_tool_call` items), Claude (`tool_use` blocks) and Cursor (tool-call events)
    by looking for tool names ending in `uncamp_<tool>`. Each call id is counted once. Only names and
    sizes are read; nothing is printed.
    """
    counts: dict[str, int] = {"total": 0, "skill_loads": 0}
    seen: set[str] = set()
    result_chars = 0
    uncamp_ids: set[str] = set()

    def visit(node, parent_id=None):
        nonlocal result_chars
        if isinstance(node, dict):
            ident = node.get("id") or node.get("call_id") or node.get("toolCallId") or parent_id
            for key in ("name", "tool", "toolName"):
                value = node.get(key)
                if isinstance(value, str):
                    tool = uncamp_tool(value)
                    if tool:
                        tag = f"{ident}:{tool}" if ident else None
                        if tag is None or tag not in seen:
                            if tag:
                                seen.add(tag)
                            counts[tool] = counts.get(tool, 0) + 1
                            counts["total"] += 1
                        if ident:
                            uncamp_ids.add(str(ident))
                        for result_key in ("result", "output"):
                            if node.get(result_key) is not None:
                                result_chars += len(json.dumps(node[result_key]))
                    if key == "name" and value == "Skill" and "uncamp" in json.dumps(node.get("input", "")):
                        counts["skill_loads"] += 1
            if node.get("type") == "tool_result" and str(node.get("tool_use_id")) in uncamp_ids:
                result_chars += len(json.dumps(node.get("content")))
            command = node.get("command")
            if isinstance(command, (str, list)) and SKILL_PATH.search(json.dumps(command)):
                key = f"skill:{ident}"
                if key not in seen:
                    seen.add(key)
                    counts["skill_loads"] += 1
            for value in node.values():
                visit(value, ident)
        elif isinstance(node, list):
            for value in node:
                visit(value, parent_id)

    for event in events:
        visit(event)
    counts["uncamp_tokens_estimate"] = result_chars // 4
    return counts


def host_tokens(events: list[dict]) -> int | None:
    """Total host-reported tokens (input + output) for a session's events, if reported."""
    total = 0
    found = False
    app_server_total = None  # codex app-server reports a running thread total; keep the last one
    for event in events:
        if event.get("method") == "thread/tokenUsage/updated":
            running = ((event.get("params") or {}).get("tokenUsage") or {}).get("total") or {}
            app_server_total = int(running.get("inputTokens") or 0) + int(running.get("outputTokens") or 0)
            continue
        usage = None
        if event.get("type") == "turn.completed":
            usage = event.get("usage")
        elif event.get("type") == "result":
            usage = event.get("usage")
        if isinstance(usage, dict):
            found = True
            total += sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens",
                                                            "cache_read_input_tokens", "cache_creation_input_tokens",
                                                            "inputTokens", "outputTokens", "cacheReadTokens"))
    if app_server_total is not None:
        return total + app_server_total
    return total if found else None


def to_json(obj) -> dict:
    return asdict(obj)
