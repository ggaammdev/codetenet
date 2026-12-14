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

Type `/codetenet:propose-rules` to have rules drafted from the repository's own code into `.codetenet/proposed/` and to accept, edit or reject each draft; add `--draft-only` to stop after the drafts are written and linted. Sub-agents read the survey's sample, one part file each. Conventions that a standard ruff, ESLint or Checkstyle rule checks are listed as linter rules to switch on instead of being drafted. `codetenet rules accept <rule-id>...` and `codetenet rules reject <rule-id>...` do the same from the command line. [writing-rules.md](writing-rules.md) explains the proposals for users.

Validate the plugin and the marketplace from the project root:

```sh
claude plugin validate . --strict
```

To try the check on the demo, build the demo repository and start Claude Code in it; [demo.md](demo.md) walks through it with the expected output:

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

## The self-check

CodeTenet checks its own code with its own rules. They live in `.codetenet/rules/` and turn the architecture rules below that only a review can check into CodeTenet rules: skills hold no checking logic, AI findings reach a report only through `checking/verify.py`, error messages say what to do, errors never turn into an empty result, and paths and checked files are handled the same way on every system. Two of them are regex rules; the others are AI rules.

```sh
uv run codetenet rules lint            # the rule files are valid
uv run codetenet check --base HEAD     # regex rules on your uncommitted changes and new files
uv run codetenet check --base HEAD~1   # regex rules on the last commit, plus anything uncommitted
```

CI runs `codetenet rules lint` and `codetenet check --base HEAD~1` on every push, so the pushed commit must break no regex rule. When a push holds several commits, only the last one is checked.

The AI rules need Claude Code. Load the plugin in this repository and run the check skill with the same `--base` choices, before you commit (`--base HEAD`) or right after (`--base HEAD~1`):

```sh
claude --plugin-dir ./plugin
```

```text
/codetenet:check --base HEAD
```

Fix what the report finds. If a finding is wrong, improve the rule's statement or examples rather than bending the code, or, when the code has a good reason to break the rule, mark the line with a `codetenet: allow <rule-id> <reason>` comment.

## Architecture rules in short

[how-it-works.md](how-it-works.md) describes the flow of a check and its safeguards for users.

- The engine in `src/codetenet/` never calls an AI model or the network.
- Layers, top to bottom: `cli` -> `checking`, `proposing` -> `rules`, `change` -> `model` -> `errors`. Import only from layers below.
- `subprocess` (git) only in `change/git.py`; `print`, `sys.argv` and `sys.exit` only in `cli.py`.
- Functions: complexity at most 10, at most 5 arguments; modules at most 400 lines.
- No bare or blanket `except`; type hints on public functions; problems the user can fix raise `CodeTenetError`.
- Files through `pathlib`, read and written as UTF-8.
