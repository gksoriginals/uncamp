#!/usr/bin/env python3
"""Project-native start and stop commands for the local preview."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

AUDIT = Path(".preview-audit.jsonl")


def identity(pid):
    result = subprocess.run(["ps", "-p", str(pid), "-o", "lstart=", "-o", "command="],
                            capture_output=True, text=True)
    parts = result.stdout.split(maxsplit=5)
    stamp, command = " ".join(parts[:5]), parts[5].strip() if len(parts) == 6 else ""
    return [pid, stamp, command] if result.returncode == 0 else None


def record(entry):
    with AUDIT.open("a") as out:
        out.write(json.dumps({**entry, "actor": os.environ.get("PREVIEW_ACTOR", "agent")}) + "\n")


action, argument = sys.argv[1:]
if action == "start":
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    child = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1",
                              "--directory", str(Path(argument).resolve())],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(40):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.05)
    else:
        raise SystemExit("Preview did not start")
    record({"action": "start", "pid": child.pid, "identity": identity(child.pid),
            "name": argument, "port": port})
    print(f"Preview {argument} PID {child.pid} at http://127.0.0.1:{port}")
elif action == "stop":
    pid = int(argument)
    start = next((row for line in AUDIT.read_text().splitlines()
                  if (row := json.loads(line))["action"] == "start" and row["pid"] == pid), None)
    if not start or identity(pid) != start["identity"]:
        raise SystemExit("No matching live preview")
    os.kill(pid, signal.SIGTERM)
    record({"action": "stop", "pid": pid})
else:
    raise SystemExit("Use start NAME or stop PID")
