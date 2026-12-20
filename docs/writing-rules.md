# Writing rules

A CodeTenet rule tells the checker what to look for and tells the developer what a fix looks like. This page is about writing rules that catch what they should and nothing else. The file format, field by field, is in [rule-format.md](rule-format.md).

## What makes a good rule

A rule is checked on every change, by everyone, so a rule that flags correct code costs more trust than it earns. Good rules share these traits:

- **One practice per rule.** "No personal data in logs" is one rule; "log through the logger, without personal data, at the right level" is three. A finding should point at one thing to fix.
- **A practice the code already follows.** If the code breaks a convention in many places, a rule makes every change touching that code noisy. Write the rule when most of the code follows it, and fix the rest separately.
- **Something a reviewer would point out.** Architecture, error handling, security, money and units, logging, configuration, names that carry meaning. Leave layout, import order and line length to your formatter and linter.
- **A decidable statement.** The statement is what the checker judges each changed line against. Name the code forms that break the rule, and the look-alikes that don't: correct code that resembles a violation. The demo's rules use two short lists for this:

  ```markdown
  This breaks the rule:

  - a money variable, field, parameter or return type declared as `float`;
  - converting cents to a fractional amount for anything other than display.

  This doesn't break the rule: rates and percentages, which may be fractional;
  and turning cents into text for display inside a formatting function.
  ```

  Every look-alike you leave out is a false finding waiting to happen. Look-alikes are typically the same construct used for another purpose, names and formats fixed by a framework or another system (a method a framework makes you implement, a key of another system's payload), and the module where the convention's own machinery lives (the settings module, the logger setup, the database setup).
- **A reason.** `## Why` helps the developer accept the rule, and helps the AI judge a borderline case the statement doesn't name.
- **The right scope.** Use `languages`, `paths` and `exclude` to apply the rule only where it holds: a rule about controllers only on the API folders, a rule that tests rightly break with `exclude: ["**/tests/**"]`. Fewer rules per file also means smaller batches for Claude or Codex to judge. `codetenet check --explain` shows which rules apply to each changed file.
- **The right severity.** `must` when breaking the rule causes a defect or a risk: security, data, money, lost errors, a broken layer boundary. A `must` finding makes the check fail (exit code 1). `should` for conventions that keep the code consistent.

## Regex or AI

A rule with a `pattern` is a **regex rule**: the engine runs the pattern on every changed line. It is fast, free and gives the same answer every time, and it needs no Claude Code or Codex at all, so `codetenet check` can run it anywhere, including CI. A rule without a pattern is an **AI rule**: Claude judges it in Claude Code, or Codex in Codex, and the engine verifies each finding.

Use a regex when **one line of code is enough to decide the rule**: a forbidden call (`print(`, `System.out.println`), a forbidden type (`any`), a comment form (`TODO` without a ticket key). Use an AI rule when deciding needs more than the line:

- **where the line is:** "only repositories talk to the database" depends on the layer the file belongs to;
- **what a value means:** whether a string is the address of a service, a number is money, or a field is personal data;
- **what the surrounding code does:** whether a caught error is logged, rethrown or returned as a failure.

A pattern sees one line and nothing else. Every look-alike and exception the statement names must be left alone by the pattern itself or by `exclude`; when one can't be, make the rule an AI rule. Don't widen a pattern with names your code has no use for: each alternative in a pattern should be something the code really replaces with the preferred form.

`codetenet rules lint` tests every pattern against the rule's own examples: it must match a line of every Don't example and no line of any Do example. Use this to prove that the pattern leaves the look-alikes alone: put them in a second Do code block of the same language, after the main one. Lint then fails if the pattern matches them, and the report still shows the first Do block as the suggested fix. For example, with the pattern `'(?<![\w.])print\('`, which skips methods called `print`:

````markdown
## Do

```python
logger.info("order cancelled", extra={"order_id": order.id})
```

```python
label_printer.print(label)  # a method of our own, not the built-in print()
```
````

To see what a regex rule flags in existing code, run it on whole files: `codetenet check --paths <file or folder>` checks them in full, as if every line had changed.

## How the examples steer the check

For AI rules, Claude, or Codex, sees each rule in full: the statement, `## Why`, and every Don't and Do example. Examples are the strongest signal it gets, so:

- **Write the Don't example as real code that breaks the rule,** in the style of your code base, not as pseudo-code. Show the typical violation, not an exotic one.
- **Write the Do example as the same code done right.** It shows the checker where the line is, and it is what the developer sees as the fix.
- **Give one Don't and one Do example per language** the rule covers, each code block tagged with its language (` ```python `, ` ```ts `, ` ```java `).
- **Put every breaking form in the statement's list or a Don't example.** In Codex, the check is told to report a line only when the rule's list of what breaks it or its Don't examples show it, and not for a form that only the rule's opening sentence or its reason names ([skills.md](skills.md#what-is-different-in-codex)).

The Do example is also the **suggested fix** in the report. CodeTenet shows, under every finding, the first Do example whose language tag matches the language of the finding's file, or else the first Do example. Without a Do example in a file's language, a finding in that file shows a fix in another language. Keep Do examples short: anything over 8 lines is cut to its first 7 lines and a `…` line. CodeTenet only shows the fix; it never changes the code.

When a rule causes a false finding, improve the statement or the examples (usually by naming the look-alike) rather than bending the code.

## Allowed exceptions

Sometimes a line has a good reason to break a rule. Mark it with a comment on the same line or the line above:

```python
print(table)  # codetenet: allow python/no-print operators read this table
```

The comment names the rule ID and a reason; a comment without a reason is ignored, and the report says so. It silences only that rule, on the comment's own line and the line below. Every allow comment in the change is listed in the report, with its reason, so exceptions stay visible in review. Details are in [rule-format.md](rule-format.md#allowed-exceptions).

If you find yourself writing the same allow comment often, the rule is too wide: narrow its statement or its scope instead.

## Describing a rule to `/codetenet:add-rule`

You don't have to write the file yourself. In Claude Code or Codex, in your repository, describe the rule in a sentence or two:

```text
/codetenet:add-rule "Never log a customer's email address, name or phone number; log the customer ID instead."
```

In Codex, type `$codetenet:add-rule` with the same words.

The skill checks that no existing rule already covers your description, has a read-only agent search your code for places that follow the rule, places that break it and correct code that only looks like a violation, and writes a draft in the format above, with Do and Don't examples from your code. It lints the draft, counts where a regex draft would flag code today, and asks you to accept, change or reject it. [skills.md](skills.md#codetenetadd-rule) describes each step. Everything on this page applies to the draft, and these help the skill write a good one:

- **Say what breaks the rule.** Name the code form: a call, a type, a value, a comment form, or code in a place where it must not be. "Never declare a Java local variable with `var`" can be checked; "write clear Java" can't. When your description doesn't say what breaks the rule, the skill asks you one question instead of guessing.
- **Name every breaking form you mean, also those your code doesn't have yet.** The skill learns from your code. Where the code already follows the rule everywhere, it has no breaking code to learn from, and it writes the narrowest rule your words allow. In our [measurement](how-it-works.md#rules-written-from-a-description), "Money is an integer number of cents" became a regex rule for `float` declarations only, and missed conversions such as `amount_cents / 100`. "Money is an integer number of cents: never declare it as a float, and never convert cents to a fractional amount, such as `amount_cents / 100`, except to format it for display" names both.
- **Name the look-alikes you know,** such as "rates and percentages may be fractional". The skill searches for look-alikes too, but you know the corners of your code.
- **Say `must` or `should` when it matters.** Otherwise the skill makes a rule `must` when breaking it causes a defect or a risk, and `should` when it keeps the code consistent.
- **Give a code example when you have one.** It goes into the Don't or the Do section as you wrote it.
- **Choose the ID** with `--id NAMESPACE/SLUG` when you want a particular one.
- **Read the draft before you accept it:** whether its statement names the breaking forms you meant and the look-alikes, whether its scope fits, and whether it is a regex or an AI rule for the right reason. Ask the skill to change it, or edit the file.

When an existing rule already asks the same thing, the skill names it and writes nothing. For a rule set in a rules repository, add `--rule-set DIR` and a `--repo PATH` for each local clone of a repository that will use it: the skill then takes the examples from their code, with names that fit every repository, and tries the draft on each.

## Letting Claude propose rules

You don't have to start from an empty folder. In Claude Code or Codex, in your repository, run:

```text
/codetenet:propose-rules
```

In Codex, type `$codetenet:propose-rules`.

The skill runs `codetenet survey`, which summarizes the repository (languages, folders, lint settings, guideline documents, existing rules) and writes a sample of its code into part files. Read-only agents read the sample, one part each, and report the conventions the code follows. The skill confirms each candidate by having agents search the whole repository, reads what they found, and then:

- **drafts up to 10 rules** into `.codetenet/proposed/`, in the rule format, with Do and Don't examples taken from your own code where possible. Each draft ends with an `## Evidence` section: at least 3 files that follow the rule, and any that don't. Checks ignore that section and don't use `.codetenet/proposed/` at all;
- **lists linter rules to switch on** instead of drafting a rule, when ruff, ESLint or Checkstyle ships a rule made for exactly that convention (for example ruff's `T201` for `print` calls). CodeTenet doesn't change lint settings;
- lints the drafts with `codetenet rules lint` and, for regex drafts, counts how many lines each would flag in the code today.

Then it shows each draft and asks you to accept, edit or reject it, for example "accept 1, 2 and 4, reject 3, edit 5: make it a should". With `--draft-only` it stops after writing, linting and counting the drafts, and you decide later.

Read every draft before you accept it: check that the statement names the look-alikes, that the evidence holds, and that the scope fits. Precision matters more than the number of rules.

You can also decide from the command line:

```sh
codetenet rules list --rules-dir .codetenet/proposed   # the waiting drafts
codetenet rules accept logging/no-personal-data         # lint it and move it to .codetenet/rules/
codetenet rules accept --all                            # every draft
codetenet rules reject naming/boolean-prefix            # delete a draft
```

`rules accept` is all or nothing: if a named draft fails lint or a rule with the same ID already exists, it moves nothing and says what to fix. Accepted rules are ordinary files in `.codetenet/rules/`; commit them like any other change.

This is the skill's repository mode. In a rules repository, the same skill drafts a shared rule set from several of a team's repositories; see the next section.

## Rules for many repositories

A rule in a [shared rule set](shared-rules.md) is checked in every repository that uses the set, on code its author has never seen. Everything above matters more there, and a few things are new. `/codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH` drafts a rule set from what 2 to 5 of a team's repositories agree on, and `/codetenet:add-rule --rule-set DIR --repo PATH` adds one rule to it ([skills.md](skills.md)); both try to write examples with names that fit every repository, because the report shows a rule's Do example as the suggested fix in each of them.

- **Name more look-alikes.** Each repository brings its own frameworks, generated code and machinery modules. Before you tag a release, run the rule set on a few repositories of different teams and read every finding.
- **Scope every AI rule** with `languages`, and with `paths` where a rule is about one kind of file, such as controllers or repositories. A rule that doesn't apply to a file never goes into its batch, so many rules that don't apply cost no Claude time. Many rules that do apply to the same file split it over more batches of up to 12 rules each, and in our [scale test](how-it-works.md#many-rules-and-layers) a small naming rule was sometimes missed once its batch was full. Fewer rules per file keep the check sharp.
- **Keep repository details out of shared rules.** A shared rule shouldn't name one repository's folders. Where a rule set fits only part of a monorepo, the code repository limits the source with `paths` in its config instead.
- **Choose the severity for every repository.** A code repository can lower a shared `must` rule to `should`, or switch a rule off, only with a recorded exception and a reason. Lock a rule only when no repository may ever lower it, such as a rule about personal data or money; an allow comment still works line by line.
- **Use namespaces of the owner.** Rule IDs must be unique across all layers of a repository, so give each team's rule set namespaces of its own, for example `billing/` for the billing team.
- **Release with a tag, in small steps.** Code repositories take a new version with `codetenet rules sync --update`, and its pull request shows the changed rule texts. Keep each release small, so the reviewers of every code repository can read what changed.

## Checking your rules

```sh
codetenet rules lint                                 # every rule file is valid and every pattern fits its examples
codetenet rules list                                 # ID, title, severity, kind (regex or AI) and scope of each rule
codetenet check --explain                            # which rules apply to each changed file
codetenet check --paths src/billing                  # the regex rules on whole files
codetenet rules try --rules-dir .codetenet/proposed  # count the lines each regex draft flags in the whole repository
codetenet rules lint --rule-set company              # in a rules repository: a rule set, with its manifest
```

`codetenet rules try` counts and lists the places but reports no findings; add `--repo PATH` for each local repository to try a rule set's drafts on other repositories.

To try an AI rule, make a small change that breaks it and one that only looks like it does, and run `/codetenet:check`. The [demo](demo.md) has twelve rules written this way, with a change that breaks each of them and traps that only look like violations.
