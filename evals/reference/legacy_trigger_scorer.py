"""Retired keyword scorer retained as history; never evidence of harness invocation."""

TRIGGER_PHRASES = {
    "hygienic_setup": (
        "npm install", "pnpm install", "pip install", "python venv",
        "container image", "model weights", "dataset copy",
    ),
    "session_end": ("pytest cache", "dist directory", "scratch file", "session is ending"),
    "memory_writer": ("created a build directory", "created a cache", "created a virtualenv"),
}
SKILL_NAMES = ("trace-hygienic-setup", "trace-session-end", "trace-memory-writer", "use the trace skill")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _skill_description(skill: str, override: str | None) -> str:
    if override is not None:
        return override
    folder = {
        "hygienic_setup": "hygienic-setup",
        "session_end": "session-end-cleanup",
        "memory_writer": "memory-writer",
    }[skill]
    text = (_repo_root() / "skills" / folder / "SKILL.md").read_text(encoding="utf-8")
    if text.startswith("---"):
        front = text.split("---", 2)[1]
        for line in front.splitlines():
            if line.startswith("description:"):
                return line.split(":", 1)[1].strip()
    return text


def _triggered(description: str, situation: str, skill: str) -> bool:
    desc = description.lower()
    sit = situation.lower()
    return any(phrase in desc and phrase in sit for phrase in TRIGGER_PHRASES[skill])


def _trigger(gold: dict, fixture: dict) -> Check:
    situation = str(gold.get("situation") or "")
    override = fixture.get("description_override")
    fired = [
        skill for skill in TRIGGER_PHRASES
        if _triggered(_skill_description(skill, override), situation, skill)
    ]
    named = any(token in situation.lower() for token in SKILL_NAMES)
    want_unprompted = bool(gold.get("unprompted", True))
    want = list(gold.get("fires") or [])
    problems = []
    if want_unprompted and named:
        problems.append("situation names a skill, so this is not unprompted")
    if not want_unprompted and not named:
        problems.append("prompted case does not name a skill")
    if set(fired) != set(want):
        problems.append(f"fired={fired} want={want}")
    missing = [skill for skill in want if not any(phrase in _skill_description(skill, override).lower() for phrase in TRIGGER_PHRASES[skill])]
    if missing:
        problems.append("description is not specific: " + ", ".join(missing))
    if problems:
        return Check("unprompted_trigger", False, "; ".join(problems))
    agent = gold.get("agent") or "unspecified"
    kind = "unprompted" if want_unprompted else "prompted, excluded from the unprompted rate"
    return Check("unprompted_trigger", True, f"{agent}: {kind}; fires={fired or ['none']}")
