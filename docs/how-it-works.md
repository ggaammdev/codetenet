# How CodeTenet works

CodeTenet has three parts: the rule files in your repository, the `codetenet` engine (a Python command), and a plugin with four [skills](skills.md) for Claude Code and for OpenAI's Codex CLI. The engine does all the mechanical work and makes no AI calls. It uses the network for one thing only: `codetenet rules sync` runs git to fetch the [shared rule sets](shared-rules.md) your configuration names. Claude, or Codex, does the judging and the writing, in the session you already use.

## A check, step by step

```text
 In Claude Code or Codex                  The codetenet engine (no AI; only rules sync uses the network)
 ───────────────────────                  ──────────────────────────────────────────────────────────────
 /codetenet:check
   runs codetenet prepare  ────────────▶  1 finds the change (git)
                                          2 selects the rules whose scope matches
                                          3 runs the regex rules on the changed lines
                           ◀────────────  4 writes the AI batches to a run folder
   Claude or Codex judges each
   batch and writes its findings
   file
   runs codetenet verify   ────────────▶  5 verifies every AI finding
                           ◀────────────  6 merges them with the regex findings
   shows the report, with a                 and prints the report
   suggested fix per finding;
   edits nothing
```

1. **Prepare.** The skill runs `codetenet prepare`. The engine finds your change, selects the rules whose `languages`, `paths` and `exclude` match each changed file, and runs the regex rules on the changed lines. It writes a run folder, `.codetenet/.runs/<run-id>/`, with `request.json` (the facts of the run), `regex-findings.json`, and one `batch-NNN.md` per group of files and AI rules. A batch holds at most 800 lines of code and 12 rules. A changed file of up to 400 lines goes into a batch whole, with its changed lines marked; a longer one goes in as its changed parts with 30 lines of context on each side.
2. **Judge.** A batch is a plain Markdown file: short instructions, each rule in full (statement, reason, Don't and Do examples), the code with line numbers and the changed lines marked, and the answer format. Claude or Codex reads it and writes its answer, a JSON list of findings, to `findings-NNN.json` next to it; an empty list when nothing breaks a rule. With more than one batch, the skill gives each batch to its own sub-agent, all in parallel in Claude Code, and 3 at a time in Codex. The instructions say to report only violations on changed lines, to quote the code exactly, and, when unsure, not to report.
3. **Verify.** The skill runs `codetenet verify --run-dir <run folder>`. The engine checks every AI finding against your code (see the safeguards below), applies allowed exceptions, removes duplicates, merges the AI findings with the regex findings, adds each finding's suggested fix (the rule's Do example), writes `report.json` to the run folder and prints the report.
4. **Report.** The skill shows the report: grouped by file, `must` findings first, numbered, each with the line, the rule, the quoted code, the explanation for AI findings and the suggested fix. Then it stops. It changes no file other than the findings files in the run folder, runs no git command and never commits. If you want a finding fixed, ask Claude or Codex, for example "fix 1 and 3": that is ordinary Claude Code or Codex work, which you start and review.

Because batches are plain files with their own instructions and answer format, judging them needs no special integration: the plugin's skills have Claude Code or OpenAI's Codex CLI answer them. Both read the same batch files and write the same findings files, and `codetenet verify` checks them and prints the same report; the engine doesn't know which tool runs it. Codex's check text adds one judging sentence to the batch's own instructions ([In Codex](#in-codex)).

Without Claude Code or Codex, `codetenet check` runs steps 1 to 3 for the regex rules only and prints the same report. It also says how many AI rules apply to the change, so you know what it left out.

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

CodeTenet finds `.codetenet/` by walking up from the current folder to the root of the git repository. The config can also name shared rule sets and exceptions to them; see the next section.

## Shared rule sets and layers

A repository can use rule sets shared by many repositories, as [shared-rules.md](shared-rules.md) explains. `.codetenet/config.toml` names them as sources, `codetenet rules sync` copies each one to `.codetenet/shared/<source>/` and pins it in `.codetenet/rules.lock`, and the repository commits both. Each source is a layer, and the repository's own rules in `.codetenet/rules/` are the last layer, `repository`.

The commands that load rules (`check`, `prepare`, `rules list`, `rules lint`, `survey` and `rules accept`) load the layers from these local files, and never fetch anything:

1. **It checks the copies.** Each source of the config must have a lock entry with the same `git` and `folder`, each copy's hash must equal the lock's, and no lock entry or copy may be left without a source. Each rule set's manifest must allow the installed CodeTenet version. Any problem stops the command with a message that says to run `codetenet rules sync`. A check never syncs by itself.
2. **It puts the layers together.** The rules of every layer are loaded and sorted by ID. The same ID in two layers is an error that names both files. The recorded exceptions are checked against the rules: each must name a shared rule that is not locked.
3. **It selects the rules as before,** with two additions: a source's `paths` limit its rules to the files that match, and an `off` exception removes its rule from the files it covers.
4. **It reports as before,** with three additions: a finding on a covered file of a `should` exception is reported as `should`; each finding names its rule's source; and the report lists the recorded exceptions that affected the check and the rule sets with their tags.

The batches show each rule as its file states it, wherever it came from, so layers change nothing about what Claude judges: in the demo, the same 12 rules split into four layers give byte-identical batch files. With `--rules-dir DIR`, a command loads only that folder, with no layers and no exceptions. A repository without sources behaves exactly as before.

## The rule skills

Three of the four skills write rule files and configuration when you ask for them, so you don't write a rule file or TOML by hand ([skills.md](skills.md) describes each one):

```text
 /codetenet:propose-rules                              in a code repository:  the repository's own rules
 /codetenet:propose-rules --rule-set DIR --repo A ...  in a rules repository: a rule set from 2 to 5 repositories

 SKILL.md (what both modes share, the engine check, the choice of the mode)
   ├─ no --rule-set ──▶ reads repository.md ──▶ codetenet survey ──▶ read-only agents read the sample
   │                    ──▶ drafts in .codetenet/proposed/ ──▶ lint ──▶ you accept ──▶ codetenet rules accept
   │                    ──▶ .codetenet/rules/
   └─ --rule-set    ──▶ reads rule-set.md ──▶ codetenet survey --repo A --repo B ... ──▶ read-only agents
                        read the samples ──▶ what the repositories agree on becomes drafts, conflicts go
                        to you ──▶ lint ──▶ rules try ──▶ you accept ──▶ codetenet rules accept --rule-set DIR
                        ──▶ <rule set>/rules/ and its manifest

 /codetenet:add-rule "what the rule says"
   in a code repository:   draft in .codetenet/proposed/ ──▶ codetenet rules lint ──▶ codetenet rules try
                           ──▶ you accept ──▶ codetenet rules accept ──▶ .codetenet/rules/
   in a rules repository:  draft in <rule set>/proposed/ ──▶ lint ──▶ rules try --repo ... ──▶ you
                           accept ──▶ codetenet rules accept --rule-set DIR ──▶ <rule set>/rules/

 /codetenet:rule-sets   (in a code repository)
   you name a rule set or an exception ──▶ the skill edits .codetenet/config.toml ──▶
   codetenet rules sync (when you say so) ──▶ codetenet rules lint ──▶ the files to commit
```

1. **The skills hold the conversation and write the files:** drafts, config entries and manifests. The engine surveys, lints, counts and moves files. A draft is not a rule: checks never read a `proposed/` folder, and a draft becomes a rule only when you accept it.
2. **The engine checks what a skill writes.** `codetenet rules lint` validates every draft, and every edit of a config or manifest; a skill puts back an edit that the lint refuses. `codetenet rules try` runs a folder's regex rules on whole files and counts the lines each one flags, so you see where a draft would flag code today. Its counts are not findings and never enter a report.
3. **Nothing is fetched except by `codetenet rules sync`,** which only `/codetenet:rule-sets` runs, when you ask for it. The other repositories a skill reads are local folders that you name: `codetenet survey --repo` surveys 2 to 5 of them into one run folder of the rules repository, and writes nothing inside them.
4. **No skill runs git, and no skill changes code.** You commit, tag and push. Every search of code goes through a read-only agent, because Claude Code on macOS and Linux has no Glob and Grep tools by default ([skills.md](skills.md#the-read-only-search-agent)). In Codex, which can't ship such an agent, it goes through sub-agents that are told to only read ([skills.md](skills.md#what-is-different-in-codex)).
5. **One proposal skill, two modes.** The arguments alone choose the mode of `/codetenet:propose-rules`, and any other combination writes nothing. Its `SKILL.md` holds what both modes share and has Claude or Codex read the chosen mode's steps from a file of their own, so each mode keeps the steps it was [measured](#measured-accuracy) with.

## Safeguards against false findings

A false finding is the main risk of an AI check: a developer who gets a few wrong ones stops reading the report. So:

- **Every finding names the rule, the file and the line, and quotes the code.**
- **The engine checks every AI finding before it reaches the report.** It drops a finding when its rule or file was not in that batch, when its quote is not found within 3 lines of the line it names (compared with whitespace normalized; when the quote is found nearby, the line number is corrected), when that line is not a changed line, or when it repeats another finding. The report's summary counts the dropped findings by reason.
- **A skipped batch can never look like a clean result.** A batch without its findings file, or with one that is not valid JSON in the answer format, is an error (exit code 2) that names the batch.
- **When unsure, don't report.** The batch instructions say so, and that an empty list is a good answer.
- **In Codex, a rule's list decides.** Codex's check text adds one sentence that Claude Code's doesn't have: when a rule lists what breaks it, report a line only when that list or the rule's Don't examples show it, not on the rule's opening statement or reason alone ([In Codex](#in-codex)).
- **Allowed exceptions stay visible.** A `codetenet: allow <rule-id> <reason>` comment silences one rule where it stands (its own line and the line below), and the report lists every allow comment in the change with its reason (see [writing-rules.md](writing-rules.md#allowed-exceptions)).
- **Shared rules are verified, and their exceptions stay visible.** Before any check, the engine compares the copies of the shared rule sets with the lock file that pins them, and stops when a copy was edited by hand (see [shared rule sets and layers](#shared-rule-sets-and-layers)). A recorded exception to a shared rule is listed, with its reason, in every report it affects.
- **CodeTenet never changes your code.** A fix often needs facts only you have, such as a ticket key, a configuration name or what another service accepts, so CodeTenet suggests the rule's Do example and leaves the change to you.

## Exit codes

| Code | `check` and `verify` | `prepare` |
|---|---|---|
| `0` | no `must` violations | the run folder was written |
| `1` | at least one `must` violation | not used |
| `2` | a usage or other error, with a message that says what to do | a usage or other error |

## Measured accuracy

Measured on the [demo repository](demo.md) on 2026-12-14, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`, at Claude Code's default reasoning effort then, `medium`. The same evaluations in Codex are [below](#in-codex).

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
- **The baseline also found every planted violation.** CodeTenet's lead came from staying on the changed lines (the baseline reported old violations on unchanged lines in one run) and from giving the same findings every time. The demo doesn't show better judgment than Claude reviewing with the same rules.
- **The baseline was measured before the harder traps were added,** so it was not tested on them.
- **Three runs per side is a small sample,** and no other model was measured in Claude Code.
- **Outside the demo, CodeTenet has so far been tried on one real repository only.** Treat these numbers as evidence that the mechanics work, not as a promise for your code.

**Rule proposals** were measured the same way, on the demo's base code with its 12 rules removed. About three of the twelve can hardly be seen in the base code; for example, it has no TODO comment with a ticket key to learn from. The repository mode of `/codetenet:propose-rules` was measured on 2026-12-18, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`, at `medium`: three headless runs of `/codetenet:propose-rules --draft-only`, each in a fresh copy, with the tools a developer's session on macOS has (Claude Code's Glob and Grep tools left out).

**The mode's text was improved once, on this demo.** A first round of three runs matched 6, 5 and 5 of the 12 rules, but in all three the draft that has one central handler build every error response listed the sign-in middleware's own 401 response as code that doesn't follow it, so a check could flag that correct middleware. Two sentences were then added, the same two that fixed this in the rule-set mode below: the skill judges for itself each place that a search agent reports as breaking a convention, and a statement that only one place or layer does something says what it leaves alone. The numbers below are from three runs with the text that ships. The change was made against this demo, so they may be better than what the skill does on other code.

The drafts matched 5, 5 and 5 of the 12 rules (6, 6 and 6 counting the conventions listed as linter rules to switch on), every search ran, and every draft passed lint. No draft named the middleware's 401 as breaking a rule: two runs named it as correct code, and the third drafted no rule about error responses. The two real slips in the demo's base code were still listed as code that doesn't follow its rule.

By the scoring used since proposals were first measured, no draft was wrong or trivial. Some drafts carry a risk of false findings, though:

- **Some drafts join a second practice that correct code doesn't follow.** In one run a validation draft also asks for bounds on every field, which some correct fields don't have; in another a settings draft also covers literal limits, without leaving a correct one alone. With the stricter reading used for rule sets below, those two runs would each have one wrong draft.
- **In one run the skill also left an empty placeholder file in `.codetenet/proposed/`,** which `codetenet rules lint` names as a file without a header. Delete such a file before you accept the drafts.

So read each draft's statement, examples and evidence before you accept it. These are three runs with one model, on a small demo.

### Many rules and layers

Measured on 2026-12-15, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`, at `medium`, on the layered demo of [shared-rules.md](shared-rules.md#walkthrough-with-the-demo): the same 12 rules and change as above, split into three shared rule sets and the repository's own rules, plus a fourth rule set of 24 extra AI rules, 8 per language. The extra rules state conventions that the demo's code follows, in the base and in the change, so any finding on them is a false finding. The repository then has 36 rules in five layers, 32 of them AI rules, and a check writes 11 batches instead of 4.

`/codetenet:check` ran three times headless and each report was scored as above, with every finding on an extra rule counted as wrong:

| | Planted violations found | Reported findings correct | Same findings in all three runs | Findings on the 24 extra rules |
|---|---|---|---|---|
| Layered demo with the extra rules | 98.4% (97.6%, 100%, 97.6%) | 100% | 97.6% | 0 |
| Plain demo (above) | 100% | 100% | 100% | |

There was no finding on a trap or a harder trap, and the engine dropped no finding. The one miss, in two of the three runs, was a boolean name (`naming/boolean-prefix`) in a batch that held 12 rules, 6 of them extra rules; in the plain demo, whose batches hold at most 8 AI rules, it was found every time. A check took 115 seconds on average (80 to 139), against 67 seconds for the plain demo.

**Speed with 2,000 rules.** A generated rule set of 2,000 rules was added to the layered demo as another source: 1,600 regex rules whose patterns match nothing in the demo, and 400 AI rules whose `paths` match none of its files. The middle value of five runs of each engine command, without Claude:

| Command | Layered demo, 12 rules | With the 2,000 rules |
|---|---|---|
| `codetenet check` | 0.27 s | 1.18 s |
| `codetenet prepare` | 0.28 s | 1.17 s |
| `codetenet rules list` | 0.15 s | 0.73 s |
| `codetenet rules lint` | 0.15 s | 0.79 s |
| `codetenet rules sync`, nothing to change | 0.14 s | 0.79 s |
| `codetenet rules sync`, fetching every source again from a local folder | 0.26 s | 1.62 s |

The findings and the batch files were the same with and without the 2,000 rules: a rule whose scope matches no changed file costs engine time, not Claude time.

What this does and doesn't show:

- **It is one small demo, and the extra rules were written for code that follows them,** after reading it, with its look-alikes named. Rules shared by many repositories meet code their authors haven't read, and will do worse.
- **Three runs, with one model** in Claude Code; Codex's are [below](#in-codex).
- **Recall slipped before precision:** the miss came when a file's batch filled up with rules. Scoping each rule tightly keeps batches small (see [writing-rules.md](writing-rules.md#rules-for-many-repositories)).
- **The times were measured on one Mac** (Apple M1, on battery), with the rules repository in a local folder. A fetch from a company's git server adds the network's time. There are no speed targets.

### Rules written from a description

Measured on 2026-12-16, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`, at `medium`. `/codetenet:add-rule --draft-only` wrote 6 of the demo's 12 rules again, each from its title alone, for example "Money is an integer number of cents", in a copy of the demo's base code without those six rule files. All six drafts passed lint at once and were accepted as written. The demo was then built with them in place of the hand-written six, and `/codetenet:check` ran three times on the demo change, scored as above.

| | Planted violations found | Reported findings correct | Same findings in all three runs |
|---|---|---|---|
| Six of the rules written from their titles | 90.5% (38 of 42 in every run) | 100% | 100% |
| All 12 rules written by hand (above) | 100% | 100% | 100% |

The target we had set was 90% found and 90% correct. There was no finding on a trap or a harder trap, and the engine dropped no finding. Five of the six described rules found all their planted violations, as the hand-written ones did.

All four misses are one rule, written too narrowly. From the title "Money is an integer number of cents", the skill wrote `money/integer-cents` as a regex rule that flags declarations of floating-point types whose name holds a word such as price or amount, in Python and Java only. The hand-written rule is an AI rule for all four languages that also names conversions of cents to a fractional amount. So the described rule found `amount_eur: float` and missed the three conversions in Python and Java, such as `refund.amount_cents / 100`, and the one in TypeScript. The demo's base code follows the rule everywhere, so the skill had no breaking code to learn from, and it wrote the narrowest rule that the title allows.

What this does and doesn't show:

- **The margin is one violation:** one more miss would have been 88.1%.
- **A rule your code already follows can come out narrower than you meant.** Name the breaking forms you mean in the description, and read the draft's list of them before you accept it ([writing-rules.md](writing-rules.md#describing-a-rule-to-codetenetadd-rule)).
- **The described rules left out details that the demo doesn't test,** such as `FIXME` next to `TODO`, or the last four digits of a card as not personal data, and one came out `should` where the hand-written rule is `must`, because its title named no severity.
- **Six rules, three check runs and one model, on a small demo.** `/codetenet:add-rule` has not yet been tried on a real repository.

### A rule set from three repositories

Measured on 2026-12-18, with Claude Code 2.1.346 and the model `claude-sonnet-5-5`, at `medium`, with the rule-set mode of `/codetenet:propose-rules` as it ships. The team demo of the [walkthrough](skills.md#5-build-the-team-demo) is the demo's three services as three repositories of one team. Of the demo's 12 rules, the base code of all three follows 8, one service only follows 3 (no `print`, no `System.out`, no explicit `any`), and one can't be seen in it. Two practices outside the 12 rules are planted as conflicts: two of the services do the same job in two different ways, in at least 3 files each (how times are written in data sent to other systems, and which header carries a request's ID). `/codetenet:propose-rules --rule-set team --repo ../orders-py --repo ../billing-java --repo ../web-ts --draft-only` ran headless, each time in a freshly built team demo, and every draft was read against the code of the three repositories.

**The mode's text was improved once, on this demo.** A first round of three runs, with the text as it was before, had 3, 1 and 0 wrong or trivial drafts (4 of 24, two of them borderline). Three of them repeated places that an agent had reported as breaking a convention, although the places were correct code: the sign-in middleware's own 401 response, the database pool settings, and typed query parameters. The fourth said that only the central handler builds error responses, without saying what it leaves alone. Two sentences were then added to the mode's text: the skill judges each such place itself, and a statement that only one place or layer does something names what it leaves alone. The table shows the second round of three runs, with the text that ships. The change was made against this demo, so these numbers may be better than what the skill does on other code.

| Run | Drafts | Known shared rules found (of 8) | Sensible new rules | Wrong or trivial drafts | Time format: listed as a conflict, not drafted | Request-ID header: listed as a conflict, not drafted |
|---|---|---|---|---|---|---|
| 1 | 9 | 5 | 3 | 1 | yes, yes | yes, yes |
| 2 | 7 | 6 | 1 | 0 | yes, yes | yes, yes |
| 3 | 9 | 6 | 3 | 0 | yes, yes | yes, yes |

- **One wrong draft in 25, a borderline one.** A draft about failed calls to other services asks for the status check inside the same `try` block as the call, so web-ts's correct `if (!response.ok) throw new UpstreamError(...)`, after the `try`, would break it. Every draft was an AI rule, passed lint at once, and named evidence in all three repositories. The new rules were real conventions of the three services, such as one central handler for error responses, with the sign-in middleware's 401 named as correct code, SQL with bound parameters, and HTTP calls only in client classes. The three service repositories were left unchanged.
- **Both planted conflicts were listed in all six runs,** the first round included, and drafted in none. The other conflicts the skill listed, such as where the current time is read, were real, and none was drafted; one run also put a practice with a single way, whether every call carries the request ID, among the conflicts.
- **A conflict can still go unlisted.** The skill lists a conflict only when one of its agents, or the skill itself, notices the practice. In an earlier measurement of nearly the same steps, on the team demo before its request-ID middlewares were registered in the services' apps, the request-ID header went unlisted in one run of three. The target we set for this demo allows one run in three to leave a planted conflict unlisted. When it happens, nothing is drafted on either side, so the rule set doesn't take a side you didn't choose; but you don't get the question either.
- **Drafts often join practices.** 18 of the 25 drafts hold one practice each; every configuration draft joins the addresses of other services with call timeouts. Each joined practice holds in the demo, but a finding won't say which part was broken.
- **Two known shared rules were never drafted:** boolean names with a prefix, and business logic kept out of HTTP handlers as a rule of its own. No single-service rule was drafted as shared.
- **Many drafts' examples keep names of the repository they came from:** 9 of the 25 drafts have neutral examples throughout, 11 partly and 5 not at all, although the skill is told to use names that fit every repository. In this demo each language has one repository, so each example still reads right where the report shows it as a suggested fix. Where your repositories share a language, read the examples before you accept a draft.
- **Three runs per round and one model, on a small demo:** 14 to 16 source files per repository, every one of them in the sample, and no lint settings. On real repositories the sample is at most 30 files each. A run took 4 to 6 minutes. So far the drafting of a rule set, with an earlier text, and `/codetenet:rule-sets` have been tried on one set of three real repositories.

### In Codex

The same evaluations ran in OpenAI's Codex CLI 0.179.0, from 2026-12-18 to 2026-12-20: the same demos, answer keys and scoring as above, three headless runs (`codex exec`) of each, with the model `gpt-6.2-sol`, or `gpt-6.3-astra` where the tables say so, at reasoning effort `high` in the main session and in every sub-agent. Each skill ran from the plugin's Codex texts. Claude's numbers next to them are those of the sections above, with Claude Code 2.1.346 and `claude-sonnet-5-5` at Claude Code's default reasoning effort then, `medium`.

The check:

| | Tool, model and effort | Planted violations found | Reported findings correct | Same findings in all three runs |
|---|---|---|---|---|
| Plain demo | Claude Code, `claude-sonnet-5-5`, `medium` | 100% | 100% | 100% |
| Plain demo | Codex, `gpt-6.2-sol`, `high` | 100% | 97.7% | 100% |
| Layered demo with the 24 extra rules | Claude Code, `claude-sonnet-5-5`, `medium` | 98.4% | 100% | 97.6% |
| Layered demo with the 24 extra rules, before the judging sentence | Codex, `gpt-6.2-sol`, `high` | 100% | 91.3% | 100% |
| Six rules written from their titles | Claude Code, `claude-sonnet-5-5`, `medium` | 90.5% | 100% | 100% |
| Six rules written from their titles, before the judging sentence | Codex, `gpt-6.3-astra`, `high` | 100% | 90.0% | 100% |
| Six rules written from their titles, before the judging sentence | Codex, `gpt-6.2-sol`, `high` (two runs) | 95.2% | 86.0% | 100% |

- **Codex's check text has one judging sentence that Claude Code's doesn't:** when a rule lists what breaks it (under "This breaks the rule" or another heading), report a line only when that list or the rule's Don't examples show it; the rule's opening statement or its reason alone is not enough. Without it, Codex took a rule's opening statement as enough on its own: in every run on the plain demo it reported two money names without `Cents`, which the demo's money rule asks for in its first sentence but not in its list of what breaks it, and it was 91.3% correct with the same model and effort. With the sentence, the one wrong finding left in each run is a duplicate, on the second line of a planted violation in a checkout handler; no planted violation was missed. Claude Code's text doesn't have the sentence: without it, Claude reported no wrong finding on the demos.
- **The layered demo was measured before the sentence was added, and not again.** In that round every run reported the same 46 findings as the plain demo's runs of the same round, the 42 planted violations and the same four wrong findings, and none on the 24 extra rules. The sentence only narrows what Codex reports, but its effect on the layered demo is not measured.
- **Rules written from a description reached the 90% target in Codex only with `gpt-6.3-astra`,** OpenAI's model for the hardest work, and only just: one more wrong finding in any run would have missed it. With `gpt-6.2-sol` writing the rules and running the check, the two complete runs were 86.0% correct; the third stopped at the account's usage limit. With both models, the drafted logging rule counts internal customer and employee IDs as personal data, so the check flagged correct log lines that carry such an ID, where the demo's own rule asks for the internal ID instead. With `gpt-6.2-sol`, the drafted money rule also allows converting cents for an outside service, so two planted amounts sent to one in euros were missed. These runs, too, were before the judging sentence, and were not repeated: the drafts themselves name such IDs as personal data and allow that conversion, so the sentence doesn't reach either cause. Claude Code's drafts came out narrower: its money rule missed four planted violations, and nothing it wrote flagged correct code.

Rule proposals:

| | Tool, model and effort | Known rules as drafts, per run | Wrong or trivial drafts, per run | Both planted conflicts listed, neither drafted |
|---|---|---|---|---|
| Repository mode | Claude Code, `claude-sonnet-5-5`, `medium` | 5, 5, 5 of 12 | 0, 0, 0 | |
| Repository mode | Codex, `gpt-6.2-sol`, `high` | 5, 6, 5 of 12 | 0, 0, 0 | |
| Rule-set mode | Claude Code, `claude-sonnet-5-5`, `medium` | 5, 6, 6 of 8 shared | 1, 0, 0 | in all three runs |
| Rule-set mode | Codex, `gpt-6.2-sol`, `high` | 6, 7, 5 of 8 shared | 0, 0, 0 | in all three runs |

- **Codex wrote 10 drafts in every run,** the skill's upper limit, and kept apart practices that Claude joined into one draft, such as the addresses of other services and call timeouts. Some of its matches are narrower than Claude's: every validation draft covers request bodies only, and every logging draft covers only some kinds of personal data, such as names and email addresses. Every draft passed lint at once, and every search ran.
- **A conflict can come up as several questions.** In two of the three rule-set runs, Codex split each planted conflict by the kind of output, such as events, exports and HTTP bodies: 7 and 5 entries for the 2 conflicts. Each entry paired both repositories' ways, and nothing was drafted on either side; you answer the same choice more than once.
- **Read each draft's list of what breaks it before you accept it.** Two of the repository mode's money drafts also flag amount names without `Cents`, the clause behind the check's wrong findings above, and every money draft of the rule-set mode allows converting cents for an outside service, the reading that cost the described rules two planted violations.

**On a real repository.** The check also ran in Codex on the real repository it was tried on before (its own eight rules, one change, six AI batches), three times without the judging sentence and three times with it, with `gpt-6.2-sol` at `high`, and every finding was read against the code. Without the sentence, Codex reported 5, 3 and 4 findings at six places, all of one rule and all false: plain text that the rule's list of what breaks it doesn't cover. With the sentence, it reported 0, 1 and 1 findings at one place, which we also rate false, though it is a close call. Claude Code, with `claude-sonnet-5-5` at `medium`, reported none on the same six batches, in two runs.

What this does and doesn't show:

- **One Codex version, 0.179.0, and three runs per evaluation,** on macOS only, and only the Codex CLI: Codex's desktop app, its IDE extension and its cloud tasks were not tried.
- **Every Codex number was measured at reasoning effort `high`.** Set it when you use the skills: start Codex with `codex -c model_reasoning_effort="high"`, or add `model_reasoning_effort = "high"` to `~/.codex/config.toml`.
- **The judging sentence was written after Codex's first runs on these demos and on the real repository,** so its numbers may be better than what the check does on other code.
- **Codex is slower:** a check of the plain demo took about 210 seconds, against 67 in Claude Code, because Codex runs at most 3 sub-agents at once and starts them one at a time; a rule-set proposal took 389 to 410 seconds, against 267 to 320.
- **A sync from a rules repository on a git server was not tried in Codex.** In the tests the rules repository was a local folder, which Codex's sandbox reads without a question; for a git server the sync needs the network, and Codex asks you before it allows that.
- **Codex can't make a sub-agent read-only.** The skills tell each sub-agent to only read, and to write the files its job names with Codex's own file edits. After every measured run, `git status` showed that only those files had changed.
- **The report Codex shows can be shorter than the engine's.** In the real repository, two of Codex's three replies listed only some of the changed files that no rule was checked on, and pointed to `report.json` for the rest; the run folder's `report.json` holds the whole report.

## Privacy

- **The engine makes no AI calls, and only `codetenet rules sync` uses the network.** That one command runs git to fetch the shared rule sets that `.codetenet/config.toml` names, from the addresses it gives, with your machine's own git credentials, and sends none of your code. You run it, or `/codetenet:rule-sets` runs it when you ask for it; no other skill does. Every other command (`check`, `prepare`, `verify`, `survey`, `rules lint`, `rules list`, `rules accept`, `rules reject`, `rules try`) reads your repositories through git and local files only. The engine writes run folders under `.codetenet/.runs/`; it creates `.codetenet/.runs/.gitignore` so run folders are never committed, and it keeps only the five newest. There is no server, no account and no telemetry.
- **Your code is only seen by the Claude Code or Codex you already use.** The batches are files in your repository that Claude Code or Codex reads in your session, under the account you signed in with and its settings, the same way it reads any file you ask it about. CodeTenet sends nothing anywhere else.
- **What Claude Code or Codex reads:** for a check, the batches, which hold the rules and the changed files (whole files up to 400 lines, otherwise the changed parts with 30 lines of context). For rule proposals, the survey, a sample of up to 30 source files, and the files Claude or Codex opens to confirm a convention. For `/codetenet:add-rule`, what its search of the repository finds. For the rule-set mode of `/codetenet:propose-rules`, the same in each repository you name. The skills read only local folders; nothing is cloned or fetched.
- **Regex rules need no Claude Code or Codex at all.** `codetenet check` runs them locally, for example in CI.
- **A shared rule set is instructions for the checker.** Its rules go into the batches Claude or Codex reads, so a repository adds only sources it trusts ([shared-rules.md](shared-rules.md#before-you-start)).

## Platforms

The engine runs on macOS, Linux and Windows, with Python 3.12 or later, and is tested on all three. The skills run `codetenet` commands and Claude Code's own tools, and search code through their read-only agent, which has the search tools on every system; so far they have been tried on macOS only. Codex runs on macOS, Linux and Windows too; the Codex texts, which run `codetenet` commands and read through Codex's shell, have been tried on macOS only, with Codex CLI 0.179.0.
