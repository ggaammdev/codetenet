# Development

## Setup

You need [uv](https://docs.astral.sh/uv/) and git.

```sh
uv python install 3.12   # the version pinned in .python-version
uv sync                  # creates .venv and installs the project with its development tools
uv run codetenet --version
```

To use the `codetenet` command outside the project's environment, for example from the Claude Code skill, install it as an editable tool:

```sh
uv tool install --editable .
```

## Checks

Run these before every commit. CI runs the same checks on Linux, macOS and Windows.

```sh
uv run ruff check .                          # lint, including the architecture rules
uv run ruff format --check .                 # formatting (use `uv run ruff format .` to fix)
uv run lint-imports                          # no AI, network or subprocess imports, and the layer order
uv run python scripts/check_module_length.py # at most 400 lines per module
uv run pytest                                # smoke tests
```

## Architecture rules in short

- The engine in `src/codetenet/` never calls an AI model or the network.
- Layers, top to bottom: `cli` -> `checking`, `proposing` -> `rules`, `change` -> `model` -> `errors`. Import only from layers below.
- `subprocess` (git) only in `change/git.py`; `print`, `sys.argv` and `sys.exit` only in `cli.py`.
- Functions: complexity at most 10, at most 5 arguments; modules at most 400 lines.
- No bare or blanket `except`; type hints on public functions; problems the user can fix raise `CodeTenetError`.
- Files through `pathlib`, read and written as UTF-8.
