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

## The Claude Code plugin

The plugin lives in `plugin/`, and `.claude-plugin/marketplace.json` makes the repository a marketplace that lists it. Its skills run the `codetenet` command, so install the engine as an editable tool first (see above); edits to `src/` then take effect without reinstalling.

Load the plugin from your working copy for one session, in the repository you want to check:

```sh
claude --plugin-dir /path/to/codetenet/plugin
```

Then type `/codetenet:check` (add `--base REF` to compare with another branch). The skill shows the verified report, with a suggested fix for each finding, and changes no code; you can then ask Claude to fix findings by number. After editing a skill, run `/reload-plugins` in the session.

Validate the plugin and the marketplace from the project root:

```sh
claude plugin validate . --strict
```

To try the check on the demo, build the demo repository and start Claude Code in it:

```sh
uv run python scripts/make_demo_repo.py   # builds build/demo-repo/
cd build/demo-repo
claude --plugin-dir ../../plugin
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
