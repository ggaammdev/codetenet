# How CodeTenet works

CodeTenet has three parts: the rule files in your repository, the `codetenet` engine (a Python command), and a Claude Code plugin with two skills. The engine does all the mechanical work and makes no AI or network calls. Claude does the judging, in the Claude Code session you already use.

## A check, step by step

```text
 In Claude Code                           The codetenet engine (no AI, no network)
 ──────────────                           ────────────────────────────────────────
 /codetenet:check
   runs codetenet prepare  ────────────▶  1 finds the change (git)
                                          2 selects the rules whose scope matches
                                          3 runs the regex rules on the changed lines
                           ◀────────────  4 writes the AI batches to a run folder
   Claude judges each batch and
   writes its findings file
   runs codetenet verify   ────────────▶  5 verifies every AI finding
                           ◀────────────  6 merges them with the regex findings
   shows the report, with a                 and prints the report
   suggested fix per finding;
   edits nothing
```

1. **Prepare.** The skill runs `codetenet prepare`. The engine finds your change, selects the rules whose `languages`, `paths` and `exclude` match each changed file, and runs the regex rules on the changed lines. It writes a run folder, `.codetenet/.runs/<run-id>/`, with `request.json` (the facts of the run), `regex-findings.json`, and one `batch-NNN.md` per group of files and AI rules. A batch holds at most 800 lines of code and 12 rules. A changed file of up to 400 lines goes into a batch whole, with its changed lines marked; a longer one goes in as its changed parts with 30 lines of context on each side.
2. **Judge.** A batch is a plain Markdown file: short instructions, each rule in full (statement, reason, Don't and Do examples), the code with line numbers and the changed lines marked, and the answer format. Claude reads it and writes its answer, a JSON list of findings, to `findings-NNN.json` next to it; an empty list when nothing breaks a rule. With more than one batch, the skill gives each batch to its own sub-agent, all in parallel. The instructions say to report only violations on changed lines, to quote the code exactly, and, when unsure, not to report.
3. **Verify.** The skill runs `codetenet verify --run-dir <run folder>`. The engine checks every AI finding against your code (see the safeguards below), applies allowed exceptions, removes duplicates, merges the AI findings with the regex findings, adds each finding's suggested fix (the rule's Do example), writes `report.json` to the run folder and prints the report.
4. **Report.** The skill shows the report: grouped by file, `must` findings first, numbered, each with the line, the rule, the quoted code, Claude's explanation for AI findings and the suggested fix. Then it stops. It changes no file other than the findings files in the run folder, runs no git command and never commits. If you want a finding fixed, ask Claude, for example "fix 1 and 3": that is ordinary Claude Code work, which you start and review.

Because batches are plain files with their own instructions and answer format, judging them needs no special integration: today the plugin's skill has Claude Code answer them.

Without Claude, `codetenet check` runs steps 1 to 3 for the regex rules only and prints the same report. It also says how many AI rules apply to the change, so you know what it left out.

## What counts as your change

- **The base** is the first of these that exists: `--base REF`, `base_branch` in `.codetenet/config.toml`, `origin/HEAD`, `main`, `master`.
- **The change** is the difference between `git merge-base HEAD <base>` and your working tree, staged and unstaged, plus new files that git doesn't ignore. In a new file every line counts as changed.
- **Only changed lines can be reported.** Old violations on lines you didn't touch are left alone, so a rule can be introduced in a code base that doesn't follow it everywhere yet.
- **Always skipped:** binary files, files over 1 MB, deleted files, anything under `.codetenet/`, `node_modules/`, `dist/`, `build/`, `target/`, `bin/`, `obj/`, `.venv/`, `*.min.js` and lock files.
- **Changed files that no rule applies to** are listed at the end of the report ("No rule was checked on N changed file(s)"), so a short report never reads as if every file was found fine.

`.codetenet/config.toml` is optional:

```toml
base_branch = "main"          # the base when --base is not given
exclude = ["generated/**"]    # more files to skip, in .gitignore syntax
```

CodeTenet finds `.codetenet/` by walking up from the current folder to the root of the git repository.

## Safeguards against false findings

A false finding is the main risk of an AI check: a developer who gets a few wrong ones stops reading the report. So:

- **Every finding names the rule, the file and the line, and quotes the code.**
- **The engine checks every AI finding before it reaches the report.** It drops a finding when its rule or file was not in that batch, when its quote is not found within 3 lines of the line it names (compared with whitespace normalised; when the quote is found nearby, the line number is corrected), when that line is not a changed line, or when it repeats another finding. The report's summary counts the dropped findings by reason.
- **A skipped batch can never look like a clean result.** A batch without its findings file, or with one that is not valid JSON in the answer format, is an error (exit code 2) that names the batch.
- **When unsure, don't report.** The batch instructions say so, and that an empty list is a good answer.
- **Allowed exceptions stay visible.** A `codetenet: allow <rule-id> <reason>` comment silences one rule where it stands (its own line and the line below), and the report lists every allow comment in the change with its reason (see [writing-rules.md](writing-rules.md#allowed-exceptions)).
- **CodeTenet never changes your code.** A fix often needs facts only you have, such as a ticket key, a configuration name or what another service accepts, so CodeTenet suggests the rule's Do example and leaves the change to you.

## Exit codes

| Code | `check` and `verify` | `prepare` |
|---|---|---|
| `0` | no `must` violations | the run folder was written |
| `1` | at least one `must` violation | not used |
| `2` | a usage or other error, with a message that says what to do | a usage or other error |

## Measured accuracy

Measured on the [demo repository](demo.md) on 2026-12-14, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`.

The demo is a small shop back end in three services (Python, TypeScript and Java) with 12 rules, 4 regex and 8 AI, and one feature change of 42 files. The change contains:

- 42 planted violations, 14 per language, at least two per rule;
- 18 traps: correct code that looks like a violation at first sight;
- 6 harder traps: correct code that only careful reading tells apart from a violation;
- 3 lines with an allow comment, and 3 old violations on lines the change doesn't touch.

`/codetenet:check` ran three times, each time headless (`claude -p`) in a freshly built demo repository, and each report was scored against the demo's answer key: a finding matches a planted violation when the rule and the file are the same and the line is within 2. The baseline is what a team can do today without CodeTenet: the same 12 rules written in full into the demo repository's project memory file, which Claude Code reads at the start of every session, and Claude, with the same model, asked to review the branch against them; also three runs.

| | Planted violations found | Reported findings correct | Same findings in all three runs |
|---|---|---|---|
| CodeTenet, `/codetenet:check` | 100% (42 of 42 in every run) | 100% | 100% |
| Baseline, the rules in the project memory | 100% | 97.8% | 93.3% |

The baseline's numbers leave out its reports on the three allowed lines, because plain Claude has no allow-comment convention; counting them, it was 91.4% correct and 93.8% the same. CodeTenet reported nothing on any trap or harder trap, and the engine dropped no finding in any run. A check took 67 seconds on average, with four batches judged by four sub-agents.

What this does and doesn't show:

- **The demo is small and was written together with its rules.** The rules name their look-alikes carefully. Real code bases and rules written in a hurry will do worse.
- **The baseline also found every planted violation.** CodeTenet's lead came from staying on the changed lines (the baseline reported old violations on unchanged lines in one run) and from giving the same findings every time. The demo doesn't show better judgement than Claude reviewing with the same rules.
- **The baseline was measured before the harder traps were added,** so it was not tested on them.
- **Three runs per side is a small sample,** and other models were not measured.
- **Outside the demo, CodeTenet has so far been tried on one real repository only.** Treat these numbers as evidence that the mechanics work, not as a promise for your code.

**Rule proposals** were measured the same way, on the demo's base code with its 12 rules removed. In the last two evaluation runs of `/codetenet:propose-rules --draft-only` (`claude-sonnet-5-5`), the drafts matched 5 and 6 of the 12 rules (6 and 7 counting the conventions listed as linter rules to switch on), every draft passed lint, and none was wrong or trivial. About three of the twelve can hardly be seen in the base code; for example, it has no TODO comment with a ticket key to learn from.

## Privacy

- **The engine makes no network calls and no AI calls.** It reads your repository through git and writes run folders under `.codetenet/.runs/`. It creates `.codetenet/.runs/.gitignore` so run folders are never committed, and it keeps only the five newest. There is no server, no account and no telemetry.
- **Your code is only seen by the Claude Code you already use.** The batches are files in your repository that Claude Code reads in your session, under your Claude account and its settings, the same way it reads any file you ask it about. CodeTenet sends nothing anywhere else.
- **What Claude Code reads:** for a check, the batches, which hold the rules and the changed files (whole files up to 400 lines, otherwise the changed parts with 30 lines of context). For rule proposals, the survey, a sample of up to 30 source files, and the files Claude opens to confirm a convention.
- **Regex rules need no Claude at all.** `codetenet check` runs them locally, for example in CI.

## Platforms

The engine runs on macOS, Linux and Windows, with Python 3.12 or later, and is tested on all three. The skills run only `codetenet` commands and Claude Code's own tools; so far they have been tried by hand on macOS.
