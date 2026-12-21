# CodeTenet

CodeTenet checks your change against your company's coding rules before you open a pull request. Each rule is a small Markdown file in your repository with a "Do" and a "Don't" example: rules with a regex pattern are checked by the `codetenet` engine, and the others are judged by Claude in Claude Code, or by OpenAI's Codex, and then verified by the engine against your code. The report lists every finding with the rule's Do example as the suggested fix, and CodeTenet never changes your code.

## A rule and a report

A rule is one file under `.codetenet/rules/`. This one, from the demo, is judged by AI because it has no `pattern` (shortened here):

````markdown
---
id: logging/no-personal-data
title: No personal data in logs
severity: must
languages: [python, typescript, javascript, java]
---

Log messages and log fields never contain personal data of customers. Identify customers by their internal ID instead.

## Why

Logs are copied to many systems, kept for a long time and read by many people.

## Don't

```python
logger.info("refund requested by %s", customer.email)
```

## Do

```python
logger.info("refund requested", extra={"customer_id": customer.id})
```
````

The report, for one file of the change (an excerpt of the demo's report; the second finding comes from the regex rule `python/no-print`):

```text
services/orders-py/app/services/refunds.py
     54  must    logging/no-personal-data  No personal data in logs
         logger.info("refund requested by %s for order %s", customer.email, order.id)
         The log message contains the customer's email address instead of an internal ID.
         Suggested fix:
           logger.info("refund requested", extra={"customer_id": customer.id})
     76  must    python/no-print  Use the logger, never print
         print(f"refund {refund.id} paid out for order {order.id}")
         Suggested fix:
           logger.info("order cancelled", extra={"order_id": order.id})

42 finding(s) in 14 file(s): 28 must, 14 should. 42 of 42 changed file(s) checked against 12 rule(s). 3 allowed exception(s).
```

Every finding names the rule, the file and the line, and quotes the code. The engine drops any AI finding whose quote is not on a changed line of your code.

## Install

You need Python, git, and [Claude Code](https://code.claude.com/docs/en/setup) or OpenAI's [Codex CLI](https://developers.openai.com/codex). CodeTenet runs in both, from the same plugin: each tool reads its own texts of the four skills, which run the same `codetenet` commands and get the same verified report.

Install the engine, the `codetenet` command:

```sh
uv tool install codetenet
# or
pipx install codetenet
```

Install the Claude Code plugin with its four skills:

```sh
claude plugin marketplace add ggaammdev/codetenet
claude plugin install codetenet@codetenet
```

A plugin you installed before keeps its skills until you update it: run `claude plugin update codetenet@codetenet`, then `/reload-plugins` in Claude Code.

Or install the plugin in Codex, from the same repository:

```sh
codex plugin marketplace add ggaammdev/codetenet
codex plugin add codetenet@codetenet
```

Then start a new Codex session: the skills are there from the next session on. Keep Codex's default permissions, and set its reasoning effort to `high`, the effort every number for Codex was measured at: start Codex with `codex -c model_reasoning_effort="high"`, or add `model_reasoning_effort = "high"` to `~/.codex/config.toml`. [Skills](https://github.com/ggaammdev/codetenet/blob/main/docs/skills.md#what-is-different-in-codex) says what else is different in Codex.

## Use it

In Claude Code, in your repository, type a skill as below. In Codex, type `$` in place of the `/`, with the arguments after the skill's name in the same message, for example `$codetenet:check --base main`.

- **`/codetenet:check [--base REF]`** checks your change: everything on your branch that differs from the base branch, including uncommitted and new files. It shows the verified report with a suggested fix for each finding, and changes no code. You can then ask Claude or Codex to fix findings by number.
- **`/codetenet:propose-rules [--draft-only]`** reads your repository's code and drafts rules for the conventions it already follows into `.codetenet/proposed/`, each with evidence, for you to accept, edit or reject. In a rules repository, **`/codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH`** drafts a shared rule set instead, from what 2 to 5 local clones of a team's repositories agree on, and puts each conflict it finds between them to you; it can miss one ([measured numbers](https://github.com/ggaammdev/codetenet/blob/main/docs/how-it-works.md#a-rule-set-from-three-repositories)).
- **`/codetenet:add-rule "<what the rule says>"`** writes one rule from your description, with Do and Don't examples from your code, after checking that no rule already covers it. You accept, change or reject the draft.
- **`/codetenet:rule-sets [what to do, in words]`** manages the shared rule sets your repository uses, which the next section explains. It takes no options: you say what to do in a plain sentence, for example `/codetenet:rule-sets pin payments to v2.3.0` or `/codetenet:rule-sets stop using the payments rule set`. It adds, removes, updates or pins a rule set, and records an exception to a shared rule when you name the rule and give the reason. Without words, it shows the rule sets your repository uses and asks what to do.

You don't have to write a rule file or the configuration by hand: a skill writes them when you ask, and the engine validates what it writes. Writing them by hand still works. Rules a skill drafts wait in a `proposed/` folder, which checks never read, until you accept them. No skill runs git or changes your code. [Skills](https://github.com/ggaammdev/codetenet/blob/main/docs/skills.md) describes each one, with a walkthrough.

The engine also works without Claude Code or Codex, for the regex rules:

```sh
codetenet rules lint     # are the rule files valid?
codetenet rules list     # the rules, with severity, kind (regex or AI) and scope
codetenet check          # regex rules on your change; exit code 1 on a "must" violation
```

The checked code is read as text, never compiled or run. Supported languages: Python, TypeScript, JavaScript and Java.

## Shared rules for many repositories

Rules that several of a company's repositories share, such as those of a division, a team or a product, can live in a rules repository of their own, versioned with git tags. Nothing is imposed on every repository: each code repository chooses the rule sets it uses in `.codetenet/config.toml`, so the repositories in a company's GitHub organization can use different rule sets, or none. `codetenet rules sync` copies them in, pinned to a tag, for you to commit; it is the only command that uses the network, through git. Checks read the committed copies next to the repository's own rules, report which rule set each finding comes from, and list the exceptions a repository records, with their reasons. In Claude Code or Codex, `/codetenet:propose-rules --rule-set DIR` drafts a rule set from a team's repositories, and `/codetenet:rule-sets` writes the configuration and runs the sync when you ask. [Shared rule sets](https://github.com/ggaammdev/codetenet/blob/main/docs/shared-rules.md) explains the setup, with a walkthrough.

## Documentation

- [The five-minute demo](https://github.com/ggaammdev/codetenet/blob/main/docs/demo.md): build the demo repository and check it.
- [Skills](https://github.com/ggaammdev/codetenet/blob/main/docs/skills.md): the four skills, how you start each in Claude Code and in Codex, what each writes and never does, and a walkthrough.
- [Writing rules](https://github.com/ggaammdev/codetenet/blob/main/docs/writing-rules.md): good rules, regex or AI, examples, allowed exceptions, rule proposals.
- [Rule format](https://github.com/ggaammdev/codetenet/blob/main/docs/rule-format.md): the rule file, field by field, and the files of shared rule sets.
- [Shared rule sets](https://github.com/ggaammdev/codetenet/blob/main/docs/shared-rules.md): rules shared by the repositories that choose them, with versions, locked rules and recorded exceptions.
- [How it works](https://github.com/ggaammdev/codetenet/blob/main/docs/how-it-works.md): the flow of a check and of the rule skills, the safeguards against false findings, measured accuracy in Claude Code and in Codex, and privacy.
- [Development](https://github.com/ggaammdev/codetenet/blob/main/docs/dev.md): working on CodeTenet itself.
- [Contributing](https://github.com/ggaammdev/codetenet/blob/main/CONTRIBUTING.md): reporting bugs and wrong findings, suggesting features, pull requests.
- [Security](https://github.com/ggaammdev/codetenet/blob/main/SECURITY.md): reporting a vulnerability privately.

## Roadmap

The planned work is tracked in the [issues labeled `roadmap`](https://github.com/ggaammdev/codetenet/issues?q=label%3Aroadmap). Comments on those issues are welcome, whether you would use a feature or have a case it should cover.

## License

Apache License 2.0. See [LICENSE](https://github.com/ggaammdev/codetenet/blob/main/LICENSE).
