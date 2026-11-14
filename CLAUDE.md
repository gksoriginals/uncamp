# Trace

@AGENTS.md

@docs/agent-policy.md

<!-- trace-rule:start -->
## Trace

Use the Trace skills without being asked: trace-hygienic-setup before an install or environment setup (npm install, pnpm install, pip install, a python venv, a container image, model weights, or a dataset copy), trace-session-end when a session is ending and it left a pytest cache, dist directory, or scratch file, and trace-memory-writer when the session created a build directory, created a cache, or created a virtualenv. Doubtful storage goes to Decide-later. Do not guess, and do not delete anything from a hook.
<!-- trace-rule:end -->
