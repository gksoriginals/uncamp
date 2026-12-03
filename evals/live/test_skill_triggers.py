import json
import unittest

from run_skill_triggers import cursor_trace_event


class CursorTraceEventTests(unittest.TestCase):
    def test_deduplicates_matching_call_ids(self):
        seen = set()
        event = {"type": "tool_call", "call_id": "1", "name": "trace_note_workload"}
        self.assertEqual(cursor_trace_event(event, seen), (True, len(json.dumps(event))))
        self.assertEqual(cursor_trace_event(event, seen), (True, 0))

    def test_skill_read_and_unrelated_events(self):
        seen = set()
        event = {"type": "tool_call", "path": "trace-session-end/SKILL.md"}
        self.assertEqual(cursor_trace_event(event, seen), (True, len(json.dumps(event))))
        self.assertEqual(cursor_trace_event({"type": "message", "name": "trace_note_workload"}, seen), (False, 0))
        self.assertEqual(cursor_trace_event({"type": "tool_call", "name": "other"}, seen), (False, 0))
