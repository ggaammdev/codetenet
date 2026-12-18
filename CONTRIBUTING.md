# Contributing

Thank you for helping with CodeTenet. Reports of wrong findings are as welcome as code: they are how the checks get more precise.

## Report a problem or suggest a feature

[Open an issue](https://github.com/ggaammdev/codetenet/issues/new/choose) and pick a template:

- **Bug report:** a command fails, crashes or does something other than the docs say.
- **Wrong or missed finding:** the report flags code that follows the rule (a false positive), or misses code that breaks it. Include the rule file, the few code lines and what you expected. Strip private code first: a small made-up example that shows the same thing is best.
- **Feature request:** something CodeTenet should do. The planned work is in the [issues labeled `roadmap`](https://github.com/ggaammdev/codetenet/issues?q=label%3Aroadmap); add to one of them if it covers your idea.

Report a security vulnerability privately, never in an issue: see [SECURITY.md](SECURITY.md).

## Change the code

For anything larger than a small fix, open an issue first, so we can agree on the approach before you write it.

[docs/dev.md](docs/dev.md) explains the setup with uv and how to try the plugin from your working copy. Run its [checks](docs/dev.md#checks) before you open a pull request. CI runs them for pushes to this repository's own branches (on Linux; the tests also on macOS and Windows on `main`), not for pull requests from forks, so run them yourself:

```sh
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
uv run python scripts/check_module_length.py
uv run pytest
uv run codetenet rules lint            # the self-check: CodeTenet's own rules are valid
uv run codetenet check --base main     # and your branch breaks none of its regex rules
```

Keep to the [architecture rules](docs/dev.md#architecture-rules-in-short). Most important: the engine in `src/codetenet/` never calls an AI model, reaches the network only when `codetenet rules sync` runs git to fetch rule sets, imports only from the layers below it, and runs git only in `change/git.py`. The skills hold no checking logic and never change the developer's code. CodeTenet also checks its own changes with its own rules; [the self-check](docs/dev.md#the-self-check) shows how.

The code CodeTenet checks, including the demo's Java, TypeScript and Python, is read as text: never compiled, run or installed.

## License

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE), the license of this project.
