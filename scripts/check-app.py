#!/usr/bin/env python3
"""Compile and run Trace's current macOS app acceptance checks."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if sys.platform != "darwin":
        print("App acceptance checks require macOS and the SwiftUI SDK.", file=sys.stderr)
        return 2

    build = ROOT / "build" / "DerivedData" / "AppChecks"
    build.mkdir(parents=True, exist_ok=True)
    module_cache = build / "ModuleCache.noindex"
    fixture_root = ROOT / ".trace" / "tmp" / f"app-checks-{uuid.uuid4().hex}"
    fixture_root.mkdir(parents=True)
    home = fixture_root / "home"
    home.mkdir()
    fake_cli = fixture_root / "tracectl"
    fake_cli.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >> \"$TRACE_TEST_LOG\"\n"
        "case \"$1\" in\n"
        "  status) /bin/cat \"$TRACE_STATUS_FIXTURE\" ;;\n"
        "  prefs) printf '%s\\n' '{\"contract\":\"trace.cli/prefs\",\"contract_version\":\"1.3\",\"preferences\":{}}' ;;\n"
        "  memory) printf '%s\\n' '{\"contract\":\"trace.cli/memory\",\"contract_version\":\"1.3\"}' ;;\n"
        "  *) printf 'unexpected command: %s\\n' \"$*\" >&2; exit 64 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    fake_cli.chmod(0o755)
    log = fixture_root / "tracectl.log"

    sources = sorted(
        str(path.relative_to(ROOT))
        for path in (ROOT / "app" / "Trace").rglob("*.swift")
        if path.name != "TraceApp.swift"
    )
    binary = build / "TraceStoreChecks"
    compile_command = [
        "swiftc", "-parse-as-library", "-swift-version", "5",
        "-module-cache-path", str(module_cache), "-o", str(binary),
        *sources,
        "app/Checks/ActivityChecks.swift",
        "app/Checks/TraceStoreChecks.swift",
    ]
    subprocess.run(compile_command, cwd=ROOT, check=True)

    environment = os.environ.copy()
    environment.update({
        "HOME": str(home),
        "TRACECTL_PATH": str(fake_cli),
        "TRACE_STATUS_FIXTURE": str(fixture_root / "status.json"),
        "TRACE_TEST_LOG": str(log),
    })
    subprocess.run([str(binary), str(fixture_root)], cwd=ROOT, env=environment, check=True)
    print(f"Acceptance fixture and CLI log: {fixture_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
