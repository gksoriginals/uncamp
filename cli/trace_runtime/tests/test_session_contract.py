"""Contract checks for session baseline, stop policy, and locks.

These cover the approved idle-baseline behavior. Storage graders and fixtures
are not modified here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from trace_runtime.project_root import is_ephemeral_root
from trace_runtime.project_root import load_index, upsert_project
from trace_runtime.core import SchemaError, validate_memory_event

INSTALLER = REPO / "scripts" / "install_project.py"








class ConcurrencyTests(unittest.TestCase):

    def test_index_upserts_do_not_drop_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index.md"
            mem = Path(tmp) / "memory"
            mem.mkdir()
            errors = []
            barrier = threading.Barrier(2)

            def write(project_id):
                try:
                    barrier.wait(timeout=2)
                    for _ in range(20):
                        upsert_project(
                            index, project_id=project_id, memory_log=mem,
                            roots=[str(Path(tmp) / project_id)],
                        )
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=write, args=(name,)) for name in ("alpha", "beta")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(errors, errors)
            ids = {row["id"] for row in load_index(index)["projects"]}
            self.assertEqual(ids, {"alpha", "beta"})


class IndexAndRecordTests(unittest.TestCase):
    def test_ephemeral_roots_skip_the_user_index(self):
        self.assertTrue(is_ephemeral_root("/tmp/clone"))
        self.assertTrue(is_ephemeral_root("/private/tmp/clone"))
        self.assertTrue(is_ephemeral_root("/var/folders/xx/clone"))
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "trace-home"
            home.mkdir()
            previous = os.environ.get("TRACE_HOME")
            os.environ["TRACE_HOME"] = str(home)
            try:
                index = home / "index.md"
                mem = Path(tmp) / "memory"
                mem.mkdir()
                upsert_project(index, project_id="throwaway", memory_log=mem, roots=["/tmp/trace-clone"])
                self.assertFalse(index.is_file())
                upsert_project(index, project_id="real", memory_log=mem, roots=["/Users/example/real"])
                ids = [row["id"] for row in load_index(index)["projects"]]
                self.assertEqual(ids, ["real"])
            finally:
                if previous is None:
                    os.environ.pop("TRACE_HOME", None)
                else:
                    os.environ["TRACE_HOME"] = previous








if __name__ == "__main__":
    unittest.main()
