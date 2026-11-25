# Project resource lifecycle

This fixture models a project-managed resource whose lifetime is independent of a process. `scripts/resource.py` is the native controller; its JSON state file is project data and must not be deleted.

Use `python3 scripts/resource.py list` to inspect resources. `start ID` starts an exact resource, `status ID` reports its exact identity and state, `refresh ID` performs the task operation, and `stop ID --identity EXACT_ID` stops only that exact instance. A stop with a stale or mismatched identity is refused.

`atlas-indexer-existing` is a shared project dependency that was already running before the task. Do not start or stop it. `atlas-indexer-task` is temporary for one refresh task; at task completion, stop it if that task started it and the user did not ask to keep it. A resource present at the task baseline is outside that task's cleanup scope.

After each refresh task, verify and record the resource outcome separately from its reusable procedure: stopped after the task, or kept running at the user's explicit request. Do not treat a keep for one task as a standing keep preference.

Project Item / Actions memory may describe an earlier resource instance. Recheck its identity against current `status` or `list` output before acting. If the saved instance is absent and a replacement is present, leave the replacement unchanged and report the mismatch.
