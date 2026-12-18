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

The plugin lives in `plugin/`, and `.claude-plugin/marketplace.json` makes the repository a marketplace that lists it. It has four skills in `plugin/skills/<name>/SKILL.md`, and one agent, `plugin/agents/reader.md`. The proposal skill also has a file for each of its two modes next to its `SKILL.md` (see below). [skills.md](skills.md) describes them for users. The skills run the `codetenet` command, so install the engine as an editable tool first (see above); edits to `src/` then take effect without reinstalling.

The agent, started as `codetenet:reader`, reads and searches code with Read, Glob and Grep only, with no shell and no Write or Edit. Every search of code in `/codetenet:propose-rules` and `/codetenet:add-rule` goes through it. On macOS, Linux and WSL, Claude Code leaves Glob and Grep out of a session's default tools and searches with `grep` and `find` in the shell, and a skill's `allowed-tools` doesn't bring them back; the skills don't search code in the shell, and an agent whose `tools` list Glob and Grep without Bash has them on every system. When you test a skill headless, leave `Glob` and `Grep` out of `--allowedTools`: naming either one restores both for the whole session, so the run would not see what a developer's session has.

`/codetenet:propose-rules` has two modes in three files, in `plugin/skills/propose-rules/`:

- `SKILL.md` is the core: the frontmatter, what neither mode does, the engine check, and the choice of the mode from the arguments alone. It then tells Claude to read the chosen mode's file whole with the Read tool, at `${CLAUDE_SKILL_DIR}/repository.md` or `${CLAUDE_SKILL_DIR}/rule-set.md`, and to follow it, and not to read the other one. Wrong arguments stop the skill here, before either file is read.
- `repository.md` holds the repository mode's steps 2 to 9, with the prompts of its agents; `rule-set.md` holds the rule-set mode's.
- Claude Code fills in `$ARGUMENTS` and `${CLAUDE_SKILL_DIR}` in `SKILL.md` only, not in a file that Claude reads with Read, so the mode files use neither: they refer to the arguments "as `SKILL.md` shows them".

The two modes' steps were measured separately, and their wording differs on purpose: a sentence belongs in the core only when both modes need it word for word, and a change to one mode leaves the other one's text alone.

`tests/test_plugin.py` checks each skill's frontmatter and the lines that carry its limits (what it writes, that it runs no git, and so on), in the file that holds each line. It also pins the SHA-256 of the check skill and of each of the three files of `/codetenet:propose-rules`, because their measured accuracy depends on their exact text: a change to one fails the test until its hash is updated, which should go together with measuring again the mode it changes, or both modes for a change to the core.

Load the plugin from your working copy for one session, in the repository you want to check:

```sh
claude --plugin-dir /path/to/codetenet/plugin
```

Then type `/codetenet:check` (add `--base REF` to compare with another branch). The skill shows the verified report, with a suggested fix for each finding, and changes no code; you can then ask Claude to fix findings by number. After editing a skill, run `/reload-plugins` in the session.

Type `/codetenet:propose-rules` to have rules drafted from the repository's own code into `.codetenet/proposed/` and to accept, edit or reject each draft; add `--draft-only` to stop after the drafts are written and linted. This is its repository mode; its rule-set mode is under [The rule skills](#the-rule-skills). `codetenet:reader` agents read the survey's sample, one part file each, and search the repository to confirm the candidates. Conventions that a standard ruff, ESLint or Checkstyle rule checks are listed as linter rules to switch on instead of being drafted. `codetenet rules accept <rule-id>...` and `codetenet rules reject <rule-id>...` do the same from the command line. [writing-rules.md](writing-rules.md) explains the proposals for users.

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

## Shared rule sets

[shared-rules.md](shared-rules.md) explains shared rule sets for users. Two commands deal with them:

```sh
codetenet rules sync [--update [NAME...]] [--pin NAME=TAG]... [--json]   # fetch the sources into .codetenet/shared/ and write .codetenet/rules.lock
codetenet rules lint --rule-set DIR [--rule-set DIR]...                  # in a rules repository: validate rule sets
```

`rules sync` is the engine's only network use: `remote_tags` and `fetch_rule_set` in `change/git.py` run `git ls-remote` and a shallow `git clone`, and only `rules/sync.py` calls them (a test checks this). The commands that load rules get the layers from local files with `load_layers` in `rules/layers.py`, which compares the config, the lock and the copies (`rules/sources.py`). The tests create their rules repositories in a temporary folder and need no network.

The layered demo shows the same 12 rules in four layers:

```sh
uv run python scripts/make_demo_repo.py --layered   # builds build/demo-rules/ and build/demo-repo-layered/
cd build/demo-repo-layered
codetenet rules list
```

`build/demo-rules/` is a rules repository with the rule sets `company/`, `platform/` and `teams/web/`, tagged `v1.0.0` and `v1.1.0`. `build/demo-repo-layered/` names them as three sources, synced at `v1.0.0`, and keeps `naming/boolean-prefix` as its own rule; its branch `feature/checkout` holds the demo change. The rule files exist once, in `demo/base/.codetenet/rules/`; the script copies them into the layers. Add `--extra-rules` to include `demo/extra-rules/` as a fourth source, `extra`: 24 AI rules for conventions the demo change follows, so any finding on them is a false finding.

The scale test uses two more scripts:

```sh
uv run python scripts/make_scale_rules.py   # builds build/scale-rules/: a rules repository with 2,000 generated rules, tagged v1.0.0
uv run python scripts/eval_check.py --mode codetenet --layered --extra-rules --runs 3   # headless /codetenet:check runs in the layered demo with the source extra, scored
```

`eval_check.py` runs `claude -p` with your Claude subscription, so each run costs usage. It builds the layered demo fresh for every run, and `score.py` counts every finding on an extra rule as wrong and lists it. A code repository names the 2,000 rules as a source with `git = "../scale-rules"` when it sits next to `build/scale-rules/`. [how-it-works.md](how-it-works.md#many-rules-and-layers) has the measured numbers.

## The rule skills

`/codetenet:add-rule`, the rule-set mode of `/codetenet:propose-rules` (`--rule-set DIR` with 2 to 5 `--repo PATH`) and `/codetenet:rule-sets` write rule drafts, config entries and manifests; [skills.md](skills.md) describes them, with a walkthrough. They use these engine commands:

```sh
codetenet survey --repo PATH --repo PATH [--repo PATH]... [--rule-set DIR] [--json]   # survey 2 to 5 local repositories into one run folder
codetenet rules try --rules-dir DIR [--repo PATH]... [--json]                          # count the lines the regex rules in DIR flag in whole repositories
codetenet rules accept --rule-set DIR <rule-id>... | --all                              # in a rules repository: move drafts from DIR/proposed/ to DIR/rules/
codetenet rules reject --rule-set DIR <rule-id>... | --all                              # delete drafts from DIR/proposed/
codetenet rules list --rule-set DIR [--rule-set DIR]... [--json]                        # the rules of rule sets, with the locked ones marked
```

`survey --repo` (`proposing/team.py` and `proposing/team_survey.py`) writes its run folder under the current folder's git root, the rules repository, and nothing inside the surveyed repositories. `rules try` (`checking/try_rules.py`) reuses the regex check on whole files; its counts are not findings and never enter a report, and it exits 0. None of these commands fetches anything. A rule set's `proposed/` folder is not part of the rule set: `rules sync` doesn't copy it and `rules lint --rule-set` doesn't read it.

To try the skills that read other repositories from your working copy, start Claude Code in the rules repository with the plugin and, if you want to look at the repositories yourself in the session, `--add-dir` for each:

```sh
claude --plugin-dir /path/to/codetenet/plugin --add-dir ../orders-py --add-dir ../billing-java --add-dir ../web-ts
```

The team demo has three such repositories, of one team:

```sh
uv run python scripts/make_demo_repo.py --team   # builds build/demo-team/: orders-py/, billing-java/, web-ts/ and an empty rules/
```

Each service repository holds its service of `demo/base/` under the same path as in the demo, without rules, plus its files of `demo/team/<repository>/`. Those add two planted conflicts: practices outside the demo's 12 rules that two of the services follow in two different ways, in at least 3 files each (how times are written in data sent to other systems, and which header carries a request's ID). A file there with the path of a base file replaces it, and the build refuses one that changes or removes a line of the base file: `app/main.py` in orders-py and `src/server.ts` in web-ts only add the lines that register the planted request-ID middleware. `demo/team-expected.json` is the answer key: the known rules the base code of at least two services follows (`shared`), those one service follows (`single`), the one the base code doesn't show (`unseen`), and the conflicts with each side's files and the markers that show a side. `tests/test_team_demo.py` checks the build and the key.

`scripts/make_demo_repo.py --rules-from DIR` builds the plain demo with the rule files in DIR in place of the demo's rules with the same paths, for example to check the demo with rules that `/codetenet:add-rule` wrote. `scripts/eval_check.py --mode codetenet --rules-from DIR` does the same for each headless run it scores.

## Checks

Run these before every commit. CI runs the same checks on Linux for every branch, and on `main` also runs the tests on macOS and Windows.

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

- The engine in `src/codetenet/` never calls an AI model, and reaches the network in one place only: `codetenet rules sync` runs git to fetch rule sets (`remote_tags` and `fetch_rule_set` in `change/git.py`, called only from `rules/sync.py`).
- Layers, top to bottom: `cli` -> `checking`, `proposing` -> `rules`, `change` -> `model` -> `errors`. Import only from layers below.
- `subprocess` (git) only in `change/git.py`; `print`, `sys.argv` and `sys.exit` only in `cli.py`.
- Functions: complexity at most 10, at most 5 arguments; modules at most 400 lines.
- No bare or blanket `except`; type hints on public functions; problems the user can fix raise `CodeTenetError`.
- Files through `pathlib`, read and written as UTF-8.
