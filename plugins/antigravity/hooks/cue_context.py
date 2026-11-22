#!/usr/bin/env python3
"""SessionStart adapter. Open the host session and return Trace context."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from resolve_shared import load_shared


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="")
    args = parser.parse_args()
    result = {}
    if load_shared(Path(__file__).resolve()) is not None:
        from shared.hook_lifecycle import diagnose, read_payload, start

        try:
            result = start(read_payload(), args.host)
        except Exception as exc:
            diagnose(exc)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
