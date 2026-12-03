#!/usr/bin/env python3
"""Focused unit checks for shared skill core."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trace_runtime.project_root import load_index, upsert_project
from trace_runtime.memory import append_events, read_events, write_events_markdown
from trace_runtime.record_queue import upsert_items, write_queue
from trace_runtime.core import redact_text
from trace_runtime.trash import fingerprint, is_never_delete
from trace_runtime.core import SchemaError
from trace_runtime.trash import TrashError, move_to_trash


class SharedCoreTests(unittest.TestCase):
    def test_review_and_proposal_are_distinct(self):
        base = {
            "schema_version": 1, "event_id": "review-1", "event_type": "coverage_receipt",
            "what": {"id": "p", "kind": "project_review", "location": "/tmp/project"},
            "why": "Inspected current build output", "claim": "verified",
            "agent": {"harness": "codex", "session_id": "s"},
            "project": {"id": "p", "consumers": ["p"]},
            "created": {"at": "2026-11-14T10:00:00Z", "source": "observed"},
            "can_go_when": "not applicable", "evidence_ids": ["e1"], "correction_of": None,
            "review": {"status": "partial", "inspected": ["build"], "unreviewed": ["containers"]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            memory = Path(tmp) / "memory"
            write_events_markdown(memory, [base])
            self.assertEqual(read_events(memory)[0]["review"], base["review"])
            invalid = {**base, "review": {**base["review"], "status": "completed"}}
            with self.assertRaises(SchemaError):
                write_events_markdown(memory, [invalid])
            proposal = {**base, "event_id": "proposal-1", "event_type": "cleanup_proposal",
                        "review": None, "proposal": {"action": "move_to_trash", "reason": "Verified reusable build"}}
            write_events_markdown(memory, [proposal])
            self.assertEqual(read_events(memory)[0]["proposal"], proposal["proposal"])
            with self.assertRaises(SchemaError):
                write_events_markdown(memory, [{**proposal, "claim": "inferred"}])

    def test_redact_token(self):
        self.assertNotIn("sk-secret-token", redact_text("used sk-secret-token here"))
        self.assertIn("[redacted]", redact_text("used sk-secret-token here"))

    def test_append_and_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            log = tmp_path / "memory.jsonl"
            index = tmp_path / "index.json"
            event = {
                "schema_version": 1,
                "event_id": "e1",
                "event_type": "artifact",
                "what": {"id": "a", "kind": "build", "location": "out", "bytes": None, "completeness": "known"},
                "why": "test with sk-secret-token",
                "claim": "observed",
                "agent": {"harness": "codex", "session_id": "s1"},
                "project": {"id": "p1", "consumers": ["p1"]},
                "created": {"at": "2026-11-11T10:00:00+05:30", "source": "observed"},
                "can_go_when": "when done",
                "evidence_ids": ["t1"],
                "correction_of": None,
            }
            written = append_events(log, [event])
            self.assertNotIn("sk-secret-token", written[0]["why"])
            upsert_project(index, project_id="p1", memory_log=log, roots=[str(tmp_path)])
            from trace_runtime.project_root import load_index
            doc = load_index(index.with_suffix(".md"))
            self.assertEqual(doc["projects"][0]["id"], "p1")

    def test_project_upsert_collapses_exact_root_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trace"
            root.mkdir()
            memory = root / ".trace" / "memory"
            index_json = Path(tmp) / "index.json"
            entry = {
                "display_name": "trace", "roots": [str(root)],
                "memory_dir": str(memory), "memory_log": str(memory),
                "opt_out": False,
            }
            index_json.write_text(
                json.dumps({"schema_version": 1, "projects": [
                    {**entry, "id": "trace-hash", "agents": ["claude", "codex"]},
                    {**entry, "id": "trace"},
                ]}),
                encoding="utf-8",
            )
            upsert_project(index_json, project_id="trace-hash", memory_dir=memory,
                           display_name="trace", roots=[str(root)])
            rows = load_index(index_json.with_suffix(".md"))["projects"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], "trace-hash")
            self.assertEqual(rows[0]["agents"], ["claude", "codex"])

    def test_queue_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            item = {
                "schema_version": 1,
                "id": "dl1",
                "project_id": "p",
                "agent": "codex",
                "session_id": "s",
                "artifact_id": "a",
                "action": "remove",
                "why_doubtful": "unknown",
                "bytes": None,
                "completeness": "unknown",
                "evidence_ids": ["t1"],
                "would_resolve": "list consumers",
                "first_observed": "2026-11-11T10:00:00+05:30",
                "last_observed": "2026-11-11T10:00:00+05:30",
                "status": "open",
            }
            write_queue(path, [item])
            item2 = dict(item)
            item2["last_observed"] = "2026-11-11T10:05:00+05:30"
            item2["evidence_ids"] = ["t2"]
            items = upsert_items(path, [item2])
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["last_observed"], "2026-11-11T10:05:00+05:30")
            self.assertEqual(items[0]["evidence_ids"], ["t1", "t2"])

    def test_reject_bad_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "m.jsonl"
            with self.assertRaises(SchemaError):
                append_events(log, [{"schema_version": 1}])

    def test_fingerprint_and_trash_consent(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            target = workspace / "scratch.txt"
            target.write_text("hello", encoding="utf-8")
            fp = fingerprint(target)
            self.assertTrue(fp.startswith("file:"))
            dest = move_to_trash(
                workspace,
                "scratch.txt",
                consent=["scratch.txt"],
                expected_fingerprint=fp,
            )
            self.assertTrue(dest.exists())
            self.assertFalse(target.exists())
            with self.assertRaises(TrashError):
                move_to_trash(workspace, "missing.txt", consent=["missing.txt"])

    def test_record_only_mode_blocks_all_trash(self):
        from trace_runtime.preferences import write_mode

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            write_mode(workspace, "record_only")
            target = workspace / "build.o"
            target.write_text("obj\n", encoding="utf-8")
            with self.assertRaises(TrashError) as ctx:
                move_to_trash(workspace, "build.o", consent=["build.o"])
            self.assertIn("record-only", str(ctx.exception))
            self.assertTrue(target.exists())

    def test_never_delete_env(self):
        self.assertTrue(is_never_delete(Path.home() / "Documents" / "note.txt"))


if __name__ == "__main__":
    unittest.main()
