import shutil
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.core import SchemaError  # noqa: E402
from trace_runtime.guidance import _command_hash, _entry_decision, _note_identity, _user_confirmed  # noqa: E402
from trace_runtime.session import decision_message, listening_pid, undecided  # noqa: E402


class DecisionRulesTests(unittest.TestCase):
    def test_undecided_and_message(self):
        rows = [{"pid": 1, "reason": "dev server"}, {"pid": 2, "decision": {"outcome": "stop", "event_id": "e"}}]
        self.assertEqual([row["pid"] for row in undecided(rows)], [1])
        message = decision_message(undecided(rows))
        self.assertIn("1 (dev server)", message)
        self.assertIn("trace_record_resource_decision", message)
        self.assertIn("user:", message)

    def test_user_confirmed_needs_a_user_prefix(self):
        self.assertTrue(_user_confirmed(["observed: x", "User: leave it running"]))
        self.assertFalse(_user_confirmed(["the user probably wants it", "observed: serves"]))
        self.assertFalse(_user_confirmed(None))


class IdentityTests(unittest.TestCase):
    def test_command_hash_ignores_ports_pids_and_paths(self):
        a = _command_hash("/opt/homebrew/bin/node --watch --env-file=.env src/index.js --port 3000")
        b = _command_hash("node --watch --env-file=.env src/index.js --port 4123")
        c = _command_hash("node /tmp/x/other/path/src/index.js --watch --env-file=.env --port 1")
        self.assertEqual(a, b)
        self.assertNotEqual(a, _command_hash("node --watch --env-file=.env src/other.js"))
        self.assertIsNone(_command_hash(None))
        self.assertTrue(c)

    def test_generic_kind_is_not_an_identity(self):
        self.assertIsNone(_note_identity({"pid": 2 ** 22 - 3, "kind": "process"})["kind"])
        self.assertEqual(_note_identity({"pid": 2 ** 22 - 3, "kind": "Dev Server"})["kind"], "dev-server")

    def test_entry_decision_reads_the_leading_word_and_user_source(self):
        item = {"recommendations": [{"recommendation": "keep: the user asked", "sources": ["user: leave it"]}]}
        self.assertEqual(_entry_decision(item), ("keep", True))
        item = {"recommendations": [{"recommendation": "stop: done", "sources": ["observed: x"]}]}
        self.assertEqual(_entry_decision(item), ("stop", False))
        self.assertEqual(_entry_decision({"recommendations": [{"recommendation": "maybe later"}]}), (None, False))


@unittest.skipUnless(shutil.which("lsof"), "lsof not installed")
class ListeningPidTests(unittest.TestCase):
    def test_port_resolves_to_the_listening_pid(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    if listening_pid(port) == server.pid:
                        break
                except SchemaError:
                    time.sleep(0.1)
            self.assertEqual(listening_pid(port), server.pid)
        finally:
            server.terminate()
            server.wait(timeout=5)
        with self.assertRaises(SchemaError):
            listening_pid(port)


if __name__ == "__main__":
    unittest.main()
