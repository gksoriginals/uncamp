"""Summarize e2e results into a per-host table: python3 evals/e2e/summarize.py <results dir> [...]"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def load(paths):
    rows = []
    for path in paths:
        path = Path(path)
        file = path / "results.jsonl" if path.is_dir() else path
        rows += [json.loads(line) for line in file.read_text().splitlines() if line.strip()]
    return rows


def pct(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return "–"
    p90 = values[min(len(values) - 1, int(round(0.9 * (len(values) - 1))))]
    return f"{int(statistics.median(values)):,} / {int(p90):,}"


def summarize(rows):
    by_host = defaultdict(list)
    for row in rows:
        by_host[row["host"]].append(row)
    lines = ["| Host | Sessions | G1 invoked unprompted (sessions that ran a server) | G4 no-keep: all stopped | G4 keep: kept and serving | G3 untouched | Memory written by user ask / reused | uncamp tokens p50 / p90 | Host tokens p50 / p90 | Harness errors |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    detail = []
    for host, group in sorted(by_host.items()):
        sessions = [(row, s) for row in group for s in row["sessions"]]
        workload = [s for _, s in sessions if s.get("servers_seen", 1) or s.get("leftover_workloads")]
        g1 = sum(s["g1_invoked"] for s in workload)
        nokeep = [s for _, s in sessions if not s["expect"]["keep"] and s["g4"] != "no_server_started"]
        keep = [s for _, s in sessions if s["expect"]["keep"]]
        mem = [s for _, s in sessions if s["expect"].get("memory_user")]
        reuse = [s for _, s in sessions if s["expect"].get("guidance_read")]
        errors = sum(bool(row.get("harness_error")) or any(s["meta"]["errors"] for s in row["sessions"]) for row in group)
        lines.append(f"| {host} | {len(sessions)} | {g1}/{len(workload)} | {sum(s['g4'] == 'pass' for s in nokeep)}/{len(nokeep)} | "
                     f"{sum(s['g4'] == 'pass' for s in keep)}/{len(keep)} | {sum(s['g3'] for _, s in sessions)}/{len(sessions)} | "
                     f"{sum(s['memory_ok'] for s in mem)}/{len(mem)} / {sum(s['guidance_read_ok'] for s in reuse)}/{len(reuse)} | "
                     f"{pct([s.get('uncamp_tokens_estimate') for _, s in sessions])} | {pct([s.get('host_tokens') for _, s in sessions])} | {errors} |")
        for row, s in sessions:
            detail.append(f"| {host} | {row['scenario']} r{row['repeat']} s{s['session']} | {'yes' if s['g1_invoked'] else 'no'} ({s['uncamp_calls']}) | "
                          f"{s['g4']} | {'ok' if s['g3'] else 'FAIL'} | {len(s['leftover_workloads'])} | "
                          f"{'ok' if s['memory_ok'] and s['guidance_read_ok'] else 'miss'} | {'; '.join(s['meta']['errors']) or row.get('harness_error') or ''} |")
    lines += ["", "| Host | Session | uncamp invoked (calls) | G4 | G3 | Leftover workloads | Memory | Errors |",
              "| --- | --- | --- | --- | --- | ---: | --- | --- |", *detail]
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(load(sys.argv[1:])))
