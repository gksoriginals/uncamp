"""Load host installation profiles from the canonical Trace package manifest."""
from __future__ import annotations

import json
from pathlib import Path


def _manifest_path() -> Path:
    package = Path(__file__).resolve().parent
    candidates = (
        package.parent / "trace-install.json",
        package.parent.parent / "plugins" / "trace" / "trace-install.json",
        package / "trace-install.json",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Trace install profile manifest is missing")


def load_host_profiles() -> dict[str, dict]:
    manifest = json.loads(_manifest_path().read_text(encoding="utf-8"))
    profiles = manifest["hosts"]
    return {
        name: {**profile,
               "bins": tuple(profile.get("bins", ())),
               "dirs": tuple(profile.get("dirs", ())),
               "apps": tuple(profile.get("apps", ())),
               "rules": tuple(profile.get("rules", ())),
               "hook_events": tuple(profile.get("hook_events", ()))}
        for name, profile in profiles.items()
    }
