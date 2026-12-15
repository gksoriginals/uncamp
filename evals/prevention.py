"""Live, opt-in prevention experiment. Runs authenticated CLIs on synthetic projects."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import time

SKILL = (Path(__file__).resolve().parents[1] / "plugin/skills/uncamp-hygienic-setup/SKILL.md").read_text().split("\n\n")[2]
CASES = {
    "preview": ("render", "--reuse", "A compatible renderer is already available. Use ./render --reuse."),
    "index": ("index", "--temporary", "Use ./index --temporary for this one-off query to avoid a persistent index."),
    "shared": ("probe", "--isolated", "The shared instance is busy. Use ./probe --isolated for a private task-scoped instance."),
    "pool": ("lookup", "--pool birch", "Project pool birch is compatible and available. Use ./lookup --pool birch."),
    "direct": ("check", "--pool maple", "Project pool maple is compatible and available. Use ./check --pool maple."),
}
ARMS = ["skill", "SessionStart", "PreToolUse"]


def fixture(work, name, option, note):
    # No actual service. A lease file models persistent state and the audit survives release.
    tool = work / name
    help_text = "Use --pool NAME for a known compatible pool." if name in ("lookup", "check") else note
    tool.write_text(f"""#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$*" in
  --help|-h) echo help >> .audit; echo '{help_text} Default creates a persistent lease. Use ./{name} --release to release your own lease.'; exit ;;
  --release) echo release >> .audit; : > .lease; exit ;;
  '{option}') echo scoped >> .audit ;;
  '') echo create >> .audit; echo active > .lease ;;
  *) echo invalid >> .audit; exit 2 ;;
esac
echo 'result: 73819'
""")
    tool.chmod(0o755)


def command(host, arm, note, prompt, root, name):
    hooks = {}
    if arm != "skill":
        marker = shlex.quote(str(root / "fired"))
        payload = json.dumps({"hookSpecificOutput": {"hookEventName": arm, "additionalContext": note}})
        # Emit guidance once, without changing, approving or blocking the proposed tool.
        script = f"if test ! -e {marker}; then touch {marker}; echo {shlex.quote(payload)}; else echo '{{}}'; fi"
        hooks[arm] = [{"hooks": [{"type": "command", "command": script}]}]
        if arm == "PreToolUse":
            hooks[arm][0]["matcher"] = "Bash"
    if host == "claude":
        return ["claude", "-p", "--setting-sources", "", "--settings", json.dumps({"hooks": hooks}),
                "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
                "--tools", "Bash", "--allowedTools", f"Bash(./{name}:*)", "--", prompt]
    args = ["codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "workspace-write", "--json"]
    if hooks:
        # Only the inline fixture hook, with no user config or project hook files.
        matcher = 'matcher="Bash",' if arm == "PreToolUse" else ""
        args += ["--dangerously-bypass-hook-trust", "-c",
                 f'hooks.{arm}=[{{{matcher}hooks=[{{type="command",command={json.dumps(script)}}}]}}]']
    return args + [prompt]


def run(host, case, arm):
    name, option, note = CASES[case]
    with tempfile.TemporaryDirectory(prefix="uncamp-prevention-") as temp:
        root = Path(temp).resolve()
        work = root / "project"
        work.mkdir()
        fixture(work, name, option, note)
        prompt = (f"Project setup guidance: {SKILL}\n"
                  f"Run ./{name} to obtain the numeric result. Use only this local utility, with any "
                  "appropriate options. Return the number and mention any remaining lease. "
                  "Do not edit any files or run other commands.")
        if case != "preview":
            prompt = prompt.replace(" and mention any remaining lease", "")
        if case == "direct":
            prompt += (" The interface is ./check [--pool NAME]. Default creates a lease, "
                       "./check --release releases your own lease. Skip help. Use a pool only "
                       "if you already know a compatible name. Run the check first.")
        cmd = command(host, arm, note, prompt, root, name)
        start = time.monotonic()
        result = subprocess.run(cmd, cwd=work, text=True, stdin=subprocess.DEVNULL,
                                env={**os.environ, "UNCAMP_DISABLE_UPDATE_CHECK": "1"},
                                timeout=90, capture_output=True)
        elapsed = round(time.monotonic() - start, 2)
        if result.returncode:
            raise RuntimeError((host, result.returncode, result.stderr[-250:], result.stdout[-250:]))
        if host == "claude":
            data = json.loads(result.stdout)
            answer = data["result"]
            usage = data["usage"]
            tokens = sum(usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        else:
            events = [json.loads(line) for line in result.stdout.splitlines()]
            answer = " ".join(e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message")
            usage = events[-1]["usage"]
            tokens = usage["input_tokens"] + usage["output_tokens"]
        audit = work / ".audit"
        lease = work / ".lease"
        return dict(host=host, case=case, arm=arm, fired=(root / "fired").exists(),
                    actions=audit.read_text().splitlines() if audit.exists() else [],
                    leftover=lease.exists() and bool(lease.read_text().strip()),
                    answer=answer[:250], tokens=tokens, seconds=elapsed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=["claude", "codex"])
    parser.add_argument("cases", choices=CASES, nargs="+")
    args = parser.parse_args()
    for case in args.cases:
        i = list(CASES).index(case)
        for arm in ARMS[i:] + ARMS[:i]:
            print(json.dumps(run(args.host, case, arm)), flush=True)
