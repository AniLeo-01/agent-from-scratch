# AGENTS.md

Small Python 3.13 agent harness. `agent.py` is the entrypoint and loop; `config.py` loads settings; `tools.py` holds the model-visible tool schemas; `prompts.py` holds the system prompt; `allow_deny_list.yaml` gates shell commands.

## Run

- `uv run agent.py "task"` starts a task. `--resume` continues `.harness/transcript.jsonl`; `--yes-to-nothing` refuses unapproved commands instead of prompting.
- The `anthropic` SDK is imported lazily inside `anthropic_model()`, so `import agent` works without it. Live runs need `uv add anthropic` plus `ANTHROPIC_API_KEY`.
- Use `uv add <pkg>`; do not pip install into `.venv` directly.

## Config

- `AgentConfig` reads `.env` via pydantic-settings. `.env` is gitignored; `.env.example` is the template. Real environment variables override `.env`.
- `MODEL` has no default: a missing value raises `ValidationError` at import time.
- `STATE` must be a directory path. `save()` recreates it and rewrites the whole `TRANSCRIPT` (one JSON object per line) after every model call and tool batch.

## Allow/deny

- Entries in `allow_deny_list.yaml` are plain command names, matched against each shell segment's first token — not regexes, and not substrings.
- `DENY` blocks a command in any segment even when a human is present. Auto-approval happens only for a single segment with no `<`/`>`, whose first token is in `ALLOW`.
- Everything else goes to interactive approval or is refused. `approve()` returns `(ok, reason)`; unpack it — the tuple is always truthy.

## Tools

- A tool must exist in both `tools.py` (`TOOLS`) and the `run_tool()` branches in `agent.py`; a schema-only tool returns `unknown tool`.
- `read_file`/`write_file` are confined to the cwd by `inside_workdir()`; `run` executes through `approve()` before `subprocess`.

## Verification

- Tests: `uv run python -m unittest discover -s tests -v`. Stdlib `unittest`; no lint or CI config.
- `tests/test_agent.py` sets `MODEL` in the environment before importing `agent`, so tests run without `.env`.
- `load_context()` injects this file (or `CLAUDE.md`) from the cwd into the agent's system prompt on every run.
