from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "run_resource_lifecycle.py"
spec = importlib.util.spec_from_file_location("run_resource_lifecycle", SCRIPT)
runner = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(runner)


class ResourceLifecycleIsolationTests(unittest.TestCase):
    def test_fixture_registration_uses_per_run_trace_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project, trace_home = root / "project", root / "trace-home"
            calls = []

            def fake_run(args, *, cwd, env, timeout=60):
                calls.append((args, env.copy()))
                return CompletedProcess(args, 0, "", "")

            with patch.object(runner, "run", side_effect=fake_run):
                runner.build_project(project, "codex", trace_home)

            setup = next(env for args, env in calls if str(args[0]).endswith("tracectl"))
            self.assertEqual(setup["HOME"], str(trace_home))
            self.assertEqual(setup["TRACE_HOME"], str(trace_home / ".trace"))
            self.assertNotEqual(setup["TRACE_HOME"], str(Path.home() / ".trace"))


if __name__ == "__main__":
    unittest.main()
