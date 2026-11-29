#!/usr/bin/env python3
"""Compile and run Trace's current macOS app acceptance checks."""
from __future__ import annotations

import os
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_checks(fixture_root: Path, build: Path) -> None:
    home = fixture_root / "home"
    home.mkdir()
    fake_cli = fixture_root / "tracectl"
    fake_cli.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >> \"$TRACE_TEST_LOG\"\n"
        "case \"$1\" in\n"
        "  status) /bin/cat \"$TRACE_STATUS_FIXTURE\" ;;\n"
        "  prefs) printf '%s\\n' '{\"contract\":\"trace.cli/prefs\",\"contract_version\":\"1.3\",\"preferences\":{}}' ;;\n"
        "  guidance) printf '%s\\n' '{\"contract\":\"trace.cli/guidance\",\"contract_version\":\"1.3\"}' ;;\n"
        "  delay) /bin/sleep 0.5; printf '%s\\n' '{\"contract\":\"trace.cli/prefs\",\"contract_version\":\"1.3\",\"preferences\":{}}' ;;\n"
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
        "-module-cache-path", str(build / "ModuleCache.noindex"), "-o", str(binary),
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


def main(argv: list[str] | None = None) -> int:
    if sys.platform != "darwin":
        print("App acceptance checks require macOS and the SwiftUI SDK.", file=sys.stderr)
        return 2

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-fixture", action="store_true", help="preserve the temporary fixture for debugging")
    args = parser.parse_args(argv)

    build = ROOT / "build" / "DerivedData" / "AppChecks"
    build.mkdir(parents=True, exist_ok=True)
    fixture_parent = ROOT / ".trace" / "tmp"
    fixture_parent.mkdir(parents=True, exist_ok=True)
    if args.keep_fixture:
        fixture_root = Path(tempfile.mkdtemp(prefix="app-checks-", dir=fixture_parent))
        run_checks(fixture_root, build)
        print(f"Acceptance fixture and CLI log preserved at: {fixture_root}")
    else:
        with tempfile.TemporaryDirectory(prefix="app-checks-", dir=fixture_parent) as fixture:
            run_checks(Path(fixture), build)
        print("App acceptance checks passed; temporary fixture cleaned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
