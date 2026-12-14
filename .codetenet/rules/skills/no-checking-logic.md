---
id: skills/no-checking-logic
title: Skills run codetenet commands; the engine does the checking
severity: must
paths: ["plugin/skills/**"]
---

A skill's `SKILL.md` runs `codetenet` commands, judges the batches the engine writes, and talks with the developer. Its instructions never do the engine's work: finding the changed files, choosing which files or rules to check, parsing rule files or diffs, validating or counting findings, or adding, dropping or changing findings outside what `codetenet verify` reports. When a skill needs such a step, add it to a `codetenet` command and have the skill run that command.

These are the skill's own work and fine: running a command and following what it prints, judging a batch as the batch file says, giving batches to sub-agents and making sure each batch got its findings file, rewriting a findings file that `codetenet verify` rejected, reading `report.json` to show the findings, and ordering, grouping and numbering the verified findings for the developer.

## Why

Other tools and models will run the same engine and answer the same batch files later, and they only get the same results if the logic lives in the engine. Logic written as instructions to a model also varies from run to run and can't be tested.

## Don't

```markdown
2. Run `git diff --name-only main...HEAD` to list the changed files.
3. Read the rules in `.codetenet/rules/` and keep those whose `paths` match a changed file.
4. Leave out findings whose quote is not in the file, then count the `must` findings.
```

## Do

```markdown
2. Run `codetenet prepare`, adding `--base REF` if the arguments give one, and note the run folder from its line `Run folder: <path>`.
4. Run `codetenet verify --run-dir <run folder>` and show only the findings it reports.
```
