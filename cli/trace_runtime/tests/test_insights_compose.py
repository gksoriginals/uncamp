"""Insights composer builds the design Insights payload from stored records."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trace_runtime.insights import compose_insights, normalize_host


class InsightsComposeTests(unittest.TestCase):
    def _write_session(self, root: Path, session_id: str, payload: dict) -> None:
        directory = root / ".trace" / "sessions"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{session_id}.json").write_text(json.dumps(payload), encoding="utf-8")

    def _write_memory(self, root: Path, events: list[dict]) -> None:
        from trace_runtime.memory import write_events_markdown
        write_events_markdown(root / ".trace" / "memory", events)

    def test_normalize_host_aliases(self) -> None:
        self.assertEqual(normalize_host("claude-code"), "claude")
        self.assertEqual(normalize_host("Codex CLI"), "codex")
        self.assertEqual(normalize_host("cursor-agent"), "cursor")

    def test_compose_matches_design_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trace"
            root.mkdir()
            self._write_session(root, "s-restored", {
                "session_id": "s-restored",
                "project_id": "trace",
                "agent": "claude-code",
                "started_at": "2026-11-26T10:00:00+00:00",
                "ended_at": "2026-11-26T11:00:00+00:00",
                "health": {
                    "score": 100,
                    "reliability": "reliable",
                    "passed": True,
                    "off_count": 0,
                    "label": "Back to baseline",
                    "metrics": [
                        {"id": "cpu_percent", "dimension": "health", "before": 1, "after": 1, "off": False},
                        {"id": "memory_bytes", "dimension": "health", "before": 1, "after": 1, "off": False},
                        {"id": "disk_bytes", "dimension": "health", "before": 1, "after": 1, "off": False},
                        {"id": "processes", "dimension": "health", "before": 1, "after": 1, "off": False},
                    ],
                },
                "stopped": [{
                    "pid": 42,
                    "command": "node vite",
                    "identity": {"kind": "process", "id": "42", "name": "dev-server", "executable": "/usr/bin/node"},
                }],
                "kept": [],
            })
            self._write_session(root, "s-review", {
                "session_id": "s-review",
                "project_id": "trace",
                "agent": "cursor",
                "started_at": "2026-11-26T08:00:00+00:00",
                "ended_at": "2026-11-26T09:00:00+00:00",
                "health": {
                    "score": 50,
                    "reliability": "reliable",
                    "passed": False,
                    "off_count": 1,
                    "label": "1 off",
                    "metrics": [
                        {"id": "cpu_percent", "dimension": "health", "before": 1, "after": 2, "off": True},
                        {"id": "memory_bytes", "dimension": "health", "before": 1, "after": 1, "off": False},
                    ],
                },
                "stopped": [],
                "kept": [],
            })
            self._write_memory(root, [{
                "schema_version": 1,
                "event_id": "trash-1",
                "event_type": "cleanup_outcome",
                "action": "Trashed",
                "status": "active",
                "claim": "verified",
                "why": "User approved moving this exact build tree to Trash.",
                "can_go_when": "After fingerprint check",
                "evidence_ids": ["fingerprint"],
                "correction_of": None,
                "what": {
                    "id": "derived",
                    "kind": "builds",
                    "location": str(root / "build"),
                    "bytes": 640_000_000,
                    "completeness": "known",
                },
                "cleanup": {
                    "outcome": "moved",
                    "operation_id": "op-1",
                    "trash_destination": "/tmp/Trash/build",
                },
                "agent": {"harness": "claude-code", "session_id": "s-restored"},
                "project": {"id": "trace"},
                "created": {"at": "2026-11-26T11:01:00+00:00", "source": "observed"},
            }])

            payload = compose_insights([root], project_names={str(root): "trace"})
            kpi_ids = [row["id"] for row in payload["kpis"]]
            self.assertEqual(kpi_ids, ["baseline", "conditions", "workloads", "trash"])
            baseline_kpi = payload["kpis"][0]
            self.assertEqual(baseline_kpi["value"], "1")
            self.assertEqual(baseline_kpi["detail"], "50% pass rate")
            conditions = next(row for row in payload["kpis"] if row["id"] == "conditions")
            self.assertEqual(conditions["value"], "5")
            self.assertEqual(conditions["detail"], "CPU · Mem · Disk · Proc")
            workloads = next(row for row in payload["kpis"] if row["id"] == "workloads")
            self.assertEqual(workloads["value"], "1")
            self.assertEqual(workloads["detail"], "Verified during project work")
            trash = next(row for row in payload["kpis"] if row["id"] == "trash")
            self.assertEqual(trash["unit"], "1 item")
            self.assertIn("MB", trash["value"])

            self.assertEqual(payload["baseline"]["restored"], 1)
            self.assertEqual(payload["baseline"]["completed"], 2)
            self.assertEqual(payload["baseline"]["percent"], 50)
            self.assertFalse(payload["baseline"]["healthy"])

            agents = {row["host"]: row for row in payload["agents"]}
            self.assertEqual(agents["claude"]["sessions"], 1)
            self.assertEqual(agents["claude"]["trashed_bytes"], 640_000_000)
            self.assertEqual(agents["cursor"]["sessions"], 1)

            recent = payload["recent_outcomes"]
            self.assertEqual(len(recent), 2)
            self.assertEqual(recent[0]["outcome_label"], "Restored")
            self.assertEqual(recent[0]["impact"], "610.35 MB")
            self.assertEqual(recent[0]["host_title"], "Claude Code")
            self.assertEqual(recent[1]["outcome_label"], "Review")


if __name__ == "__main__":
    unittest.main()
