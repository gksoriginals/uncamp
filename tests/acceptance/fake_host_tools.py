"""Stand-ins for `uv` and `claude` so installer tests never hit the network or the real CLI.

Importing this module puts both on PATH for the test process and its children.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_UV = f'''#!{sys.executable}
import os, sys
from pathlib import Path
args = sys.argv[1:]
if args and args[0] == "venv":
    target = Path(args[-1]); (target / "bin").mkdir(parents=True, exist_ok=True)
    link = target / "bin" / "python"
    if not link.exists(): link.symlink_to({sys.executable!r})
'''

_CLAUDE = f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
path = Path(os.environ["HOME"]) / ".claude" / "settings.json"
data = json.loads(path.read_text()) if path.is_file() else {{}}
args = [a for a in sys.argv[1:] if a not in ("--scope", "user")]
if args[:1] != ["plugin"]:
    print("2.1.0 (Claude Code)"); sys.exit(0)  # --version and anything else: touch nothing
markets = data.setdefault("extraKnownMarketplaces", {{}})
enabled = data.setdefault("enabledPlugins", {{}})
if args[:3] == ["plugin", "marketplace", "list"]:
    print("\\n".join(markets)); sys.exit(0)
if args[:3] == ["plugin", "marketplace", "add"]:
    markets["uncamp-local"] = {{"source": {{"source": "directory", "path": args[3]}}}}
elif args[:3] == ["plugin", "marketplace", "remove"]:
    markets.pop(args[3], None)
elif args[:2] == ["plugin", "install"]:
    enabled[args[2]] = True
elif args[:2] == ["plugin", "uninstall"]:
    enabled.pop(args[2], None)
else:
    sys.exit(0)
for key in ("extraKnownMarketplaces", "enabledPlugins"):
    if not data[key]: data.pop(key)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(data, indent=2) + "\\n")
'''

BIN = Path(tempfile.mkdtemp(prefix="uncamp-fake-tools-"))
for name, body in (("uv", _UV), ("claude", _CLAUDE)):
    tool = BIN / name
    tool.write_text(body)
    tool.chmod(0o755)
os.environ["PATH"] = f"{BIN}:{os.environ.get('PATH', '')}"
os.environ["UNCAMP_CLAUDE_CLI"] = str(BIN / "claude")
