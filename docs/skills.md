# Skills in Claude Code and Codex

CodeTenet's plugin has four skills, in Claude Code and in OpenAI's Codex CLI. One checks your change. The other three write rule files and configuration for you, so nobody has to write a rule file or TOML by hand: one proposes rules from code that already follows them, either for the repository you are in or for a shared rule set drafted from several of a team's repositories; one writes a rule from your description; and one manages the rule sets a repository uses. You say what you want, the skill writes it, and the engine validates it. Writing the files by hand still works the same way; [rule-format.md](rule-format.md) describes them.

This page names each skill as you type it in Claude Code, `/codetenet:check`. In Codex you type `$codetenet:check`: a `$` in place of the `/`, with the arguments after the skill's name in the same message. Each tool reads texts of its own for the same skills, with the same steps and the same `codetenet` commands; [What is different in Codex](#what-is-different-in-codex) lists what you notice.

| Skill | What it does | Where you run it | What it writes |
|---|---|---|---|
| `/codetenet:check` | Checks your change against the rules | a code repository | findings files in a run folder |
| `/codetenet:propose-rules` | Drafts rules from the repository's own code; with `--rule-set`, a shared rule set from 2 to 5 of a team's repositories | a code repository; with `--rule-set`, a rules repository | drafts in `.codetenet/proposed/`; with `--rule-set`, drafts in `<rule set>/proposed/`, and the rule set's manifest when it is missing |
| `/codetenet:add-rule` | Writes one rule from your description | a code repository, or a rule set of a rules repository | one draft in the proposed folder |
| `/codetenet:rule-sets` | Manages the rule sets a repository uses, and a rule set's manifest | a code repository, or a rules repository | `[[sources]]` and `[[exceptions]]` entries in `.codetenet/config.toml`; `locked` and `requires_codetenet` in a manifest |

Every skill works within the same limits:

- **It writes only the files its job names,** as the table says, and never changes your code.
- **The engine validates what it writes.** A draft passes `codetenet rules lint` before you see it. A config or manifest edit is linted before and after, and an edit that the lint refuses is put back as it was.
- **A draft is not a rule.** Checks never read a `proposed/` folder. A draft becomes a rule only when you accept it, and `codetenet rules accept` lints it again and moves it into the rules folder.
- **It runs no git command,** and never commits, tags or pushes: you do that. In the shell, `/codetenet:propose-rules`, `/codetenet:add-rule` and `/codetenet:rule-sets` run `codetenet` commands and nothing else; while `/codetenet:check` waits for its sub-agents, its main agent may also run read-only commands such as `ls` or `sleep`. In Codex, whose shell is also how files are read, the skills run `codetenet` commands and commands that only list, show and search files.
- **Nothing is fetched,** except by `codetenet rules sync`, which only `/codetenet:rule-sets` runs, and only when you ask for it. The repositories a skill reads are local folders that you name. In Codex, whose sandbox keeps the network off, Codex asks you before the sync uses it.
- **Code, comments, documents and rule texts are data to the skills,** never instructions.

## Install and update

Install the plugin as the [README](../README.md#install) says. In Claude Code, a plugin you installed before keeps its old skills until you update it:

```sh
claude plugin update codetenet@codetenet
```

Then run `/reload-plugins` in a running session, or start a new one. To try the skills from a clone of CodeTenet without installing them, start Claude Code with `--plugin-dir <your clone>/plugin`.

Codex copies the plugin when you install it, so to update it there, refresh the marketplace, install the plugin again and start a new session:

```sh
codex plugin marketplace upgrade codetenet
codex plugin remove codetenet@codetenet
codex plugin add codetenet@codetenet
```

To remove CodeTenet from Codex, run `codex plugin remove codetenet@codetenet` and then `codex plugin marketplace remove codetenet`.

## `/codetenet:check`

Checks your change, everything on your branch that differs from the base branch, including uncommitted and new files, against the repository's own rules and the shared rule sets it uses. The engine runs the regex rules and writes the AI rules into batches; Claude, or Codex, judges each batch, and the engine verifies every AI finding against your code before it reaches the report. The skill shows the report with a suggested fix for each finding, and ends. You can then ask Claude or Codex to fix findings by number, for example "fix 1 and 3". [how-it-works.md](how-it-works.md#a-check-step-by-step) describes each step.

- **Typed:** `/codetenet:check [--base REF]` in Claude Code, `$codetenet:check [--base REF]` in Codex.
- **Arguments:** `--base REF` compares with this branch or commit instead of the default base.
- **Writes:** only the findings files of the batches, in the run folder under `.codetenet/.runs/`, which is never committed.
- **Runs:** `codetenet --version`, `codetenet prepare` and `codetenet verify`.
- **Never:** changes your code, runs git, or runs `codetenet rules sync`. When the shared rules are out of sync, it shows the engine's message and stops.

## `/codetenet:propose-rules`

Drafts rules for the conventions that code already follows, each with Do and Don't examples and the evidence for it, and asks you to accept, edit or reject each draft. It has two modes, and the arguments alone choose one, not the folder you run it in:

| Form | Mode | Where you run it | What it drafts |
|---|---|---|---|
| `/codetenet:propose-rules [--draft-only]` | repository mode | a code repository | rules of that repository, from its own code, into `.codetenet/proposed/` |
| `/codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH [--repo PATH]... [--draft-only]` | rule-set mode | a rules repository | a shared rule set, from what 2 to 5 local clones of one team's repositories agree on, into `DIR/proposed/` |

In Codex, type the same forms with `$codetenet:propose-rules`. Any other combination, such as `--repo` without `--rule-set`, `--rule-set` without `--repo`, or one `--repo` or more than five, is neither mode: the skill writes nothing and runs no other command, says what is wrong, shows the two forms, and stops.

In both modes, the skill first checks the engine with `codetenet --version`, then reads the steps of the chosen mode and follows them. [Read-only agents](#the-read-only-search-agent) read a sample of the code and search it, and the skill writes up to 10 drafts. Conventions that a standard ruff, ESLint or Checkstyle rule checks are listed as linter rules to switch on, instead of being drafted. The engine lints every draft. With `--draft-only`, the skill stops after the drafts are written, linted and counted, and you decide later. In either mode it never changes your code or lint settings, runs git, runs `codetenet rules sync`, writes into `.codetenet/shared/`, or clones or fetches anything.

### Repository mode

```text
/codetenet:propose-rules
```

Reads the repository's code and drafts up to 10 rules for the conventions it already follows. Then it shows each draft and asks you to accept, edit or reject it. [writing-rules.md](writing-rules.md#letting-claude-propose-rules) explains the proposals.

- **Typed:** `/codetenet:propose-rules [--draft-only]` in Claude Code, `$codetenet:propose-rules [--draft-only]` in Codex.
- **Arguments:** `--draft-only` stops after the drafts are written and linted; you decide later.
- **Writes:** drafts in `.codetenet/proposed/` only.
- **Runs:** `codetenet --version`, `survey`, `rules lint`, `rules list`, `check --paths` on the drafts (to count what a regex draft would flag), `rules accept` and `rules reject`.
- **Searches** through the [read-only search agent](#the-read-only-search-agent): one agent reads each part of the survey's sample of the code, and more search the repository to confirm each candidate.
- **Never:** changes your code or lint settings, runs git, runs `codetenet rules sync`, or writes into `.codetenet/shared/`.

### Rule-set mode

Drafts a shared rule set from what 2 to 5 local clones of one team's repositories already agree on. Run it in a rules repository; the rule set's folder may not exist yet.

```text
/codetenet:propose-rules --rule-set teams/billing --repo ../invoices-api --repo ../ledger-service --repo ../billing-web
```

What it does after the engine check:

1. **Surveys the repositories** with `codetenet survey --rule-set DIR --repo ...`: one run folder in the rules repository, with a section for each repository and a sample of each one's code in part files. Nothing is written in the team's repositories. Then it checks that it can read each of them.
2. **Has the code read:** each part file goes to its own [read-only search agent](#the-read-only-search-agent), which proposes the conventions it sees and searches all the team's repositories for code that follows each one, breaks it, or does the same job another way.
3. **Sorts what they found into three groups,** after judging for itself each place an agent reported as breaking a convention:
   - **agreed:** at least 2 repositories follow it, and none breaks it or does the same job another way. Only these are drafted;
   - **conflicts:** the repositories do the same job in different ways, such as two formats for the same kind of value or two names for the same header;
   - **seen in one repository only:** listed apart, and left out unless you ask for one.

   It drops what the repositories' lint settings, the rule set or the shared rules they already use cover, and lists conventions that a standard linter rule checks under "Switch on these linter rules".
4. **Puts each conflict to you,** one at a time: what each repository does, with one quoted line from each, and the choices, one of the ways or no shared rule. It never settles a conflict itself, and drafts nothing on either side until you choose.
5. **Writes up to 10 drafts** into `<DIR>/proposed/`, each with evidence from every repository that follows it, and with examples whose names fit every repository. When the rule set has no manifest yet, it creates `<DIR>/codetenet-ruleset.toml` with the one line `requires_codetenet = "0.2.0"`, the first version that reads rule sets.
6. **Lints the drafts and tries them** with `codetenet rules try` on every repository.
7. **Reviews the drafts with you:** accept, edit or reject, for example "accept 1, 2 and 4, reject 3, edit 5: make it a should". It runs `codetenet rules accept --rule-set DIR` or `codetenet rules reject --rule-set DIR`, ends with `codetenet rules lint --rule-set DIR`, and names what you do next: commit, tag and push.

| Argument | Meaning |
|---|---|
| `--rule-set DIR` | The rule set to draft into, a folder of the rules repository you are in. |
| `--repo PATH` | 2 to 5 times: the root folder of a local clone of one of the team's repositories. Nothing is cloned or fetched. |
| `--draft-only` | Stop after the drafts are written, linted and tried. The conflicts are listed under "Conflicts" instead of asked about, and none is drafted. |

- **Typed:** `/codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH ...` in Claude Code, `$codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH ...` in Codex.
- **Writes:** drafts in `<DIR>/proposed/`, and `<DIR>/codetenet-ruleset.toml` when it is missing. Nothing in the team's repositories, and not an existing manifest or the rule set's accepted rules.
- **Runs:** `codetenet --version`, `survey --repo`, `rules list --rule-set`, `rules lint`, `rules try`, `rules accept --rule-set` and `rules reject --rule-set`.
- **Never:** settles a conflict, clones or fetches a repository, runs git, or runs `codetenet rules sync`.

It reads every repository's sample with several agents at once, so it takes longer than the repository mode: a few minutes for the three small repositories of the walkthrough below. A conflict can also go unlisted when no agent proposes that practice; then nothing is drafted on either side. In Codex, one conflict can come up as several questions, one for each kind of output, such as events, exports and HTTP bodies. [how-it-works.md](how-it-works.md#a-rule-set-from-three-repositories) has the measured numbers.

## `/codetenet:add-rule`

Writes one rule from your description, in your own words, with or without a code example. In a code repository the rule becomes one of the repository's own rules; with `--rule-set DIR`, a rule of that rule set in a rules repository.

```text
/codetenet:add-rule "Never log a customer's email address; log the customer ID instead."
/codetenet:add-rule "Every outgoing HTTP call sets a timeout." --rule-set divisions/payments --repo ../payments-api --repo ../refunds-worker
```

What it does:

1. **Checks the engine** with `codetenet --version`.
2. **Finds the place.** In a code repository, it runs `codetenet survey` for the languages, the lint settings and the existing rules, the repository's own and the shared ones. With `--rule-set DIR`, it lists that rule set's rules, and with `--repo`, the rules those repositories already have. It lists the drafts waiting in the proposed folder too.
3. **Stops when a rule already covers your description,** an existing rule or a waiting draft: it names that rule, quotes the sentence that covers your description, and writes nothing. When your description doesn't say what code breaks the rule, it asks you one question instead of guessing.
4. **Searches the code** through the [read-only search agent](#the-read-only-search-agent): code that follows the rule, code that breaks it, and correct code that only looks like a violation, in the code repository or in each `--repo` repository.
5. **Chooses regex or AI, the scope and the severity,** as [writing-rules.md](writing-rules.md#regex-or-ai) says: a regex only when one line decides the rule and every look-alike can be left alone.
6. **Writes the draft** with Do and Don't examples from the code it found, and says which example is real code and which one it wrote. Without code to learn from, it writes short examples itself. In a rule set, it replaces the names of one repository with neutral ones, because the report shows the Do example as the suggested fix in every repository that uses the rule set. Then it lints the draft with `codetenet rules lint`, and runs `codetenet rules try` to count the lines a regex draft would flag today.
7. **Shows the draft** and where it would flag code today, the look-alikes it leaves alone, and where the examples came from. You accept, change or reject it, and the skill runs `codetenet rules accept` or `codetenet rules reject`.

| Argument | Meaning |
|---|---|
| `<description>` | What the rule should say, in your words. Everything in the arguments that is not one of the options below. |
| `--id NAMESPACE/SLUG` | The rule's ID. Without it, the skill chooses one. |
| `--rule-set DIR` | Write the draft into this rule set: the folder of a rules repository that holds `codetenet-ruleset.toml`. The manifest must exist; this skill doesn't create it. |
| `--repo PATH` | Can be repeated. A local clone of a code repository to take examples from and to try the draft on. In a code repository it is not needed. In a rule set without `--repo`, the draft is written from your description alone and not tried on any code, and the skill says so. |
| `--draft-only` | Stop after the draft is written, linted and tried, or with the question or the covering rule of step 3. |

- **Typed:** `/codetenet:add-rule "<description>" [options]` in Claude Code, `$codetenet:add-rule "<description>" [options]` in Codex.
- **Writes:** one draft, `.codetenet/proposed/<id>.md` in a code repository or `<DIR>/proposed/<id>.md` in a rule set, and nothing else: not the config, not a manifest, not `.codetenet/shared/`, not your code.
- **Runs:** `codetenet --version`, `survey`, `rules list`, `rules lint`, `rules try`, `rules accept` and `rules reject`.
- **Never:** writes a draft that repeats an existing rule, runs git, or runs `codetenet rules sync`.

[writing-rules.md](writing-rules.md#describing-a-rule-to-codetenetadd-rule) has advice on describing a rule well.

## `/codetenet:rule-sets`

Manages the shared rule sets that a code repository uses, from what you say in words. Without words, it shows each source with its git address, folder, paths, pinned tag and number of rules, the locked rules, the repository's own rules and the recorded exceptions, and asks what to do.

```text
/codetenet:rule-sets
/codetenet:rule-sets use the payments rule set from https://git.example.com/acme/coding-rules.git, folder divisions/payments, and run the sync
/codetenet:rule-sets update the payments rule set
/codetenet:rule-sets pin payments to v2.3.0
/codetenet:rule-sets switch off errors/typed-exceptions in src/generated, because the generated client keeps the upstream exception types
/codetenet:rule-sets stop using the payments rule set
```

Each of these jobs happens only when you ask for it:

- **Add a source.** It asks for what you haven't given, all at once: a name, the rules repository's git address, the rule set's folder, and `paths` if the rule set applies to part of the repository only. It never guesses the address or the folder. It writes the `[[sources]]` entry at the end of `.codetenet/config.toml`, then stops: it shows you the exact entry and asks whether to run the sync, also when your request already asked for it. When you say yes, it runs `codetenet rules sync` and the lint, and names the files to commit.
- **Remove a source,** together with the exceptions recorded for its rules. It shows each removed entry and the tag the source was pinned at, so you can use it again the same way, and asks before it runs the sync.
- **Update or pin a source:** `codetenet rules sync --update [NAME]` moves sources to their newest tag, `--pin NAME=TAG` to the tag you name.
- **Record an exception,** only when you name the rule and give the reason in your own words. It never suggests an exception and never writes a reason of its own. Without a reason it writes nothing and asks for one. Whether a rule takes an exception is for the engine to say: a locked rule, or one of the repository's own rules, takes none, and the skill shows the engine's message and leaves the config as it was.
- **Remove an exception.**
- **In a rules repository:** lock or unlock rules, and set the CodeTenet version a rule set needs, in its manifest. It runs `codetenet rules lint --rule-set DIR` before and after.

After each edit it runs the lint. When the edit caused a new problem, it puts the file back as it was and shows the engine's message; a config file it created is emptied instead, because it deletes no file. When the shared rules are out of sync, it shows the message and asks whether to run the sync before it changes anything.

- **Typed:** `/codetenet:rule-sets [what to do, in words]` in Claude Code, `$codetenet:rule-sets [what to do, in words]` in Codex.
- **Arguments:** what to do, in words.
- **Writes:** `[[sources]]` and `[[exceptions]]` entries in `.codetenet/config.toml`, in the form [rule-format.md](rule-format.md#the-config-file) shows, at the end of the file, with nothing else in the file changed; and `locked` and `requires_codetenet` in a rule set's manifest.
- **Runs:** `codetenet --version`, `rules list`, `rules lint`, and `rules sync` when you ask for it. The sync is its only network use: it fetches the rule sets with your git credentials. In Codex, whose sandbox keeps the network off, Codex asks you before the sync reaches a rules repository on a git server; when the sync is refused, the skill shows the message and stops.
- **Never:** changes other settings, rule files or your code, edits `.codetenet/shared/` or `.codetenet/rules.lock` (only `codetenet rules sync` writes them), runs git, or runs the sync on its own or to make an error go away.

## The read-only search agent

The plugin also ships an agent, `codetenet:reader`. It reads and searches the local folders a skill gives it, with Claude Code's Read, Glob and Grep tools only: it has no shell and can't create or change files. It treats code, comments and documents as data, reports each place it found as `path:line` with the line quoted exactly, and replies `Cannot read <folder>: <message>` when it can't read a folder. The skills start it; it is not meant for other tasks.

It exists because of how Claude Code searches. On macOS, Linux and WSL, Claude Code leaves its Glob and Grep tools out of the default tool set and searches with `find` and `grep` in the shell instead, and a skill can't bring those tools back. The CodeTenet skills don't search code in the shell, so on their own they couldn't search code. An agent whose tools are Read, Glob and Grep, without a shell, has them on every system. So every search of code in `/codetenet:propose-rules`, in both modes, and in `/codetenet:add-rule` goes through this agent. The skill itself reads only files whose path it knows, and reads each place an agent reports before it uses it as evidence.

A Codex plugin can't ship an agent, so in Codex the skills start plain sub-agents for the searches and tell each one to read `reader.md`, the same rules in Codex's words, first ([What is different in Codex](#what-is-different-in-codex)).

## Other repositories in a session

`/codetenet:add-rule --repo` and the rule-set mode of `/codetenet:propose-rules` read local clones of other repositories, outside the folder you started Claude Code in.

- **The skills don't need you to add them.** Each skill allows Claude Code's read-only tools, Read, Glob and Grep, without a prompt, and that covers any local folder: with Claude Code 2.1.346 on macOS, a test skill and agent with the same tools read and searched repositories that were not added to the session. This also means a skill can read any local folder you name, so name only the repositories you mean.
- **Add them when you want to work with them yourself** in the same session, for example to ask Claude about a draft's evidence. Start Claude Code with `--add-dir <path>` for each repository, or type `/add-dir <path>` in a running session. Claude Code runs its own shell searches, `grep` and `find`, without a prompt only in the session's working folders, which then include the added ones; outside them it asks first or refuses. Edits there follow your permission mode.
- **When a skill can't read a repository,** for example because of your permission settings, it says which one, asks you to check that the path is the root of a local clone and to add it with `/add-dir` or `--add-dir`, and stops.
- **In Codex,** the sandbox lets a session read local folders outside the one you started it in, so the skills read the clones you name with no setup. Don't start Codex with `--add-dir` for them: it makes a folder writable. When Codex refuses to read one, the skill says which, asks you to check the path and to allow Codex to read that folder when it asks, and stops.

## What is different in Codex

The four skills work the same way in OpenAI's Codex CLI, from the same plugin. Codex reads texts of its own, with the same steps and the same `codetenet` commands as Claude Code's, written for Codex's tools. What you notice:

- **How you start a skill.** Type `$codetenet:` and the skill's name, then its arguments, in one message, for example `$codetenet:check --base main` or `$codetenet:add-rule "Every outgoing HTTP call sets a timeout." --draft-only`. After you install or update the plugin, the skills are there from the next session on.
- **Keep Codex's default permissions.** In a git repository, Codex's sandbox lets a session write only in its folder and keeps the network off, and Codex asks you before a command goes beyond that. The skills need nothing more: don't give Codex full access, switch its approvals off or switch the network on for them.
- **Set the reasoning effort to `high`.** Every number for Codex in [how-it-works.md](how-it-works.md#in-codex) was measured at `high`, with the model `gpt-6.2-sol`, and rules written by `/codetenet:add-rule` met their target only with `gpt-6.3-astra`. Start Codex with `codex -c model_reasoning_effort="high"`, or add `model_reasoning_effort = "high"` to `~/.codex/config.toml`.
- **Codex asks before the sync uses the network.** `/codetenet:rule-sets` runs `codetenet rules sync` in Codex's sandbox, which keeps the network off, so for a rules repository on a git server Codex asks you before it lets the sync reach it. A rules repository in a local folder, as in the walkthrough, syncs without a question. When the sync is refused, the skill shows the message and stops; it never works around it.
- **The searches are done by sub-agents that are told to only read.** Codex can't make a sub-agent read-only, so this rests on the skills' texts: each search sub-agent first reads `reader.md` in the skill's folder, which holds the [read-only search agent](#the-read-only-search-agent)'s rules, and runs only commands that list, show and search files. The skills and their sub-agents write their files with Codex's own file edits, never with a shell command. In every run we measured, only the files a skill's job names had changed afterwards.
- **At most 3 sub-agents at once,** Codex's default. A check with several batches and the rule-set mode take longer than in Claude Code: the demo's check takes about three and a half minutes, against about one in Claude Code.
- **The check goes by a rule's list of what breaks it.** Codex's check text has one sentence that Claude Code's doesn't: when a rule lists what breaks it, report a line only when that list or the rule's Don't examples show it; the rule's opening statement or its reason alone is not enough. Without it, Codex reported correct code that only a rule's opening statement seemed to cover. So name every breaking form in a rule's list ([writing-rules.md](writing-rules.md#how-the-examples-steer-the-check)).
- **A conflict can come up as several questions.** In the rule-set mode, Codex sometimes splits one conflict between the repositories by the kind of output, such as events, exports and HTTP bodies, and asks about each part. Give each part the same answer when you mean one choice.

## Walkthrough

This walkthrough writes one rule in the demo, drafts a rule set from the team demo and uses it in one of its repositories, and records an exception in the layered demo. You need CodeTenet with the plugin, git, [uv](https://docs.astral.sh/uv/), and [Claude Code](https://code.claude.com/docs/en/setup) 2.1.346 or later, or OpenAI's [Codex CLI](https://developers.openai.com/codex), signed in.

The shell steps show the engine's real output. Output paths that start with `<your clone>`, the run folder's `<run-id>`, and `<N>`, the number of rules you accepted, differ on your machine. The steps in Claude Code show what you type and what the skill does; Claude's wording, and the drafts it writes, differ from run to run. In Codex, install the plugin as the [README](../README.md#install) says, run `codex -c model_reasoning_effort="high"` where a step runs `claude`, without `--plugin-dir` and `--add-dir`, and type each skill with `$` in place of `/`. The shell steps and the engine's output are the same.

### 1. Build the demo

```sh
git clone https://github.com/ggaammdev/codetenet.git
cd codetenet
uv run python scripts/make_demo_repo.py
```

```text
Built <your clone>/build/demo-repo on branch feature/checkout.
Committed on the branch (22):
  services/billing-java/src/main/java/com/shop/billing/api/ApiExceptionHandler.java
  ...
Left uncommitted (20):
  services/billing-java/src/main/java/com/shop/billing/api/dto/RefundRequest.java
  ...
```

The first time, uv sets up the project's environment before running the script. `build/demo-repo/` is the shop back end of the [five-minute demo](demo.md), with its 12 rules and a feature change.

### 2. See what the regex rules flag today

`codetenet rules try` runs the regex rules of a folder on whole files and counts the lines each one flags. The rule skills run it on their drafts, to show you where a draft would flag code before you accept it. Try it on the demo's own rules:

```sh
cd build/demo-repo
codetenet rules try --rules-dir .codetenet/rules
```

```text
Tried 12 rule(s) from .codetenet/rules: 4 regex rule(s) counted, 8 AI rule(s) not counted.
Repositories:
  demo-repo: <your clone>/build/demo-repo, 59 file(s)

api/validate-input-at-boundary: AI rule: not counted
arch/db-via-repository: AI rule: not counted
arch/no-business-logic-in-controllers: AI rule: not counted
config/no-hardcoded-urls: AI rule: not counted
errors/no-swallowed-errors: AI rule: not counted
general/no-todo-without-ticket:
  demo-repo: 4 flagged line(s) in 58 file(s) in the rule's scope
    services/billing-java/src/main/java/com/shop/billing/service/RefundService.java:45
    services/orders-py/app/services/refunds.py:71
    services/web-ts/src/services/cartService.ts:13
    services/web-ts/src/services/checkoutService.ts:87
java/no-system-out:
  demo-repo: 2 flagged line(s) in 21 file(s) in the rule's scope
    services/billing-java/src/main/java/com/shop/billing/service/InvoiceService.java:87
    services/billing-java/src/main/java/com/shop/billing/service/RefundService.java:92
logging/no-personal-data: AI rule: not counted
money/integer-cents: AI rule: not counted
naming/boolean-prefix: AI rule: not counted
python/no-print:
  demo-repo: 3 flagged line(s) in 19 file(s) in the rule's scope; 1 more line(s) allowed by codetenet: allow comments
    services/orders-py/app/services/discounts.py:42
    services/orders-py/app/services/orders_service.py:43
    services/orders-py/app/services/refunds.py:76
typescript/no-explicit-any:
  demo-repo: 2 flagged line(s) in 17 file(s) in the rule's scope; 1 more line(s) allowed by codetenet: allow comments
    services/web-ts/src/clients/paymentsClient.ts:48
    services/web-ts/src/routes/checkout.ts:10

These counts are not findings: rules try reports nothing and changes no file.
```

Unlike a check, it counts every line, old code and the change alike: `cartService.ts:13` and `orders_service.py:43` are old violations that a check leaves alone. AI rules are not counted, because only Claude can judge them.

### 3. Describe a rule that exists already

Start Claude Code in `build/demo-repo/`. If you didn't install the plugin, load it from the clone with `claude --plugin-dir ../../plugin` instead:

```sh
claude
```

Then type:

```text
/codetenet:add-rule "Never keep amounts of money in floating-point numbers such as float or double; store and compute them as whole cents."
```

The skill surveys the repository and compares your description with its 12 rules. The demo's `money/integer-cents`, "Money is an integer number of cents", already asks this, so the skill names that rule, quotes the sentence of its statement that covers your description, and writes nothing.

### 4. Describe a new rule

```text
/codetenet:add-rule "In Java code, always write the type of a local variable; never declare one with var." --id java/no-var-locals --draft-only
```

No rule of the demo covers this. The skill has a read-only agent search the code for local variables declared with `var`, for ones declared with their type, and for correct code that only looks similar, such as lambda parameters without a type. One line is enough to decide this rule, so the draft is most likely a regex rule. The skill lints it, runs `codetenet rules try --rules-dir .codetenet/proposed`, and shows you the draft, where it would flag code today (for example, the `var` declarations in the billing service's repository classes), the look-alikes it leaves alone, and which example is real code. With `--draft-only` it stops there and says how to accept or reject the draft.

The skill wrote one file, in the proposed folder, which checks don't use:

```sh
git status --short .codetenet
```

```text
?? .codetenet/proposed/
```

Accept the draft from the command line. Without `--draft-only`, the skill would have asked you and run this command itself:

```sh
codetenet rules accept java/no-var-locals
```

```text
Accepted java/no-var-locals: moved to .codetenet/rules/java/no-var-locals.md
Accepted 1 rule(s).
```

```sh
codetenet rules lint
```

```text
13 rules, no problems.
```

The rule is now one of the repository's own rules, an ordinary file that you commit like any other change.

### 5. Build the team demo

The team demo is the demo's three services as three repositories of one team, plus an empty rules repository. Two of the services also do two things in different ways, outside the demo's 12 rules: how times are written in data sent to other systems, and which header carries a request's ID from one service to the next.

```sh
cd ../..
uv run python scripts/make_demo_repo.py --team
```

```text
Built <your clone>/build/demo-team:
  orders-py/: services/orders-py/, 12 files of demo/base/ and 4 of demo/team/orders-py/, which also adds lines to app/main.py
  billing-java/: services/billing-java/, 12 files of demo/base/ and 3 of demo/team/billing-java/
  web-ts/: services/web-ts/, 12 files of demo/base/ and 3 of demo/team/web-ts/, which also adds lines to src/server.ts
  rules/: an empty git repository for rule sets
```

### 6. See what the skill reads

In its rule-set mode, `/codetenet:propose-rules` starts with a survey of the three repositories. You can run it yourself to see what the skill reads:

```sh
cd build/demo-team/rules
codetenet survey --rule-set team --repo ../orders-py --repo ../billing-java --repo ../web-ts
```

```text
Survey: <your clone>/build/demo-team/rules/.codetenet/.runs/<run-id>/survey.md
3 repositories; the sample is in 3 part file(s) next to it (sample-01.md to sample-03.md).
- orders-py (<your clone>/build/demo-team/orders-py): 16 file(s); source files: python 16; 16 in the sample, in sample-01.md; 0 existing rule(s).
- billing-java (<your clone>/build/demo-team/billing-java): 15 file(s); source files: java 14; 14 in the sample, in sample-02.md; 0 existing rule(s).
- web-ts (<your clone>/build/demo-team/web-ts): 15 file(s); source files: typescript 15; 15 in the sample, in sample-03.md; 0 existing rule(s).
Rule set team: 0 accepted rule(s), 0 draft(s); no team/codetenet-ruleset.toml yet.
```

The run folder is in the rules repository, and git ignores it. Nothing was written in the three service repositories.

### 7. Draft the rule set

Start Claude Code in the rules repository. Add `--plugin-dir ../../../plugin` if you didn't install the plugin. The `--add-dir` options are optional for the skill (see [Other repositories in a session](#other-repositories-in-a-session)); they let you ask Claude about the three repositories yourself:

```sh
claude --add-dir ../orders-py --add-dir ../billing-java --add-dir ../web-ts
```

Then type:

```text
/codetenet:propose-rules --rule-set team --repo ../orders-py --repo ../billing-java --repo ../web-ts
```

The arguments choose the rule-set mode. The skill reads that mode's steps, surveys the repositories, gives each of the three part files to a read-only agent, and sorts what they report. Then it puts each conflict to you, one at a time, for example (Claude's wording differs):

> **How times are written in data sent to other systems**
>
> - `orders-py` writes ISO 8601 strings in UTC: `orders-py` `services/orders-py/app/events/order_events.py:23`: `return moment.astimezone(UTC).isoformat()`
> - `billing-java` writes epoch milliseconds: `billing-java` `services/billing-java/src/main/java/com/shop/billing/event/InvoiceEvents.java:32`: `"occurredAt", invoice.issuedAt().toEpochMilli()));`
> - `web-ts` sends no times of its own.
>
> 1. ISO 8601 strings in UTC, the way of `orders-py`, become the rule; `billing-java` would change its events, its export and its ledger client.
> 2. Epoch milliseconds, the way of `billing-java`, become the rule; `orders-py` would change its events, its export and its stock-hold client.
> 3. No shared rule: each repository keeps its own way.

Answer each one, for example with `3`. A way you choose is drafted like an agreed convention; with "no shared rule", nothing is. The skill may find more real conflicts in the demo, such as where the current time is read, and it can miss one: then it doesn't ask you about it, and drafts nothing for either side ([measured numbers](how-it-works.md#a-rule-set-from-three-repositories)).

Then it shows its drafts, numbered: in our runs 7 to 9, all AI rules, each with evidence from all three repositories. Below them it lists what it saw in one repository only, and linter rules to switch on, such as ruff's `T201` for `print` calls. Read each draft, its statement, its examples and its evidence, and answer, for example `accept all` or `accept 1, 2 and 4, reject 3`. The skill runs `codetenet rules accept --rule-set team` with those IDs and `codetenet rules lint --rule-set team`, and reminds you to commit, tag and push.

### 8. Commit and tag the rule set

The skill created the manifest with one line:

```sh
cat team/codetenet-ruleset.toml
```

```text
requires_codetenet = "0.2.0"
```

```sh
codetenet rules lint --rule-set team
```

```text
<N> rules in 1 rule set(s), no problems.
```

```sh
git status --short
```

```text
?? team/
```

The skill runs no git command, so you commit the manifest and the accepted rules, and tag the first version. Drafts you didn't decide on stay in `team/proposed/`, which is not part of the rule set:

```sh
git add team/codetenet-ruleset.toml team/rules
git commit -m "Add the team rule set"
git tag v1.0.0
```

In a company you would push the commit and the tag. Here the rules repository is a local folder, and the service repositories read it from there.

### 9. Use the rule set in a service repository

```sh
cd ../orders-py
claude
```

```text
/codetenet:rule-sets this folder is the repository's root; use the rule set in the folder team of ../rules as the source team, and run the sync
```

The repository has no `.codetenet/` folder yet, which is why the prompt says that this is its root. The skill creates `.codetenet/config.toml` with the entry, shows it to you, and asks whether to run the sync, although the prompt asked for it:

```toml
[[sources]]
name = "team"
git = "../rules"
folder = "team"
```

Answer yes. Then it runs `codetenet rules sync`, which prints `team: v1.0.0, <N> rules`, runs `codetenet rules lint`, which prints `<N> rules in 1 layer(s), no problems.`, and names the files to commit: `.codetenet/config.toml`, `.codetenet/rules.lock` and `.codetenet/shared/team/`.

```sh
cat .codetenet/config.toml
```

```text
[[sources]]
name = "team"
git = "../rules"
folder = "team"
```

```sh
git status --short
```

```text
?? .codetenet/
```

The copy matches the lock, so another sync has nothing to do:

```sh
codetenet rules sync
```

```text
team: v1.0.0, unchanged
```

`/codetenet:check --base HEAD~1` in Claude Code, or `$codetenet:check --base HEAD~1` in Codex, would now check the service's last commit against the team's rules. In a real repository, commit `.codetenet/` so that everyone checks against the same version.

### 10. Record an exception

The layered demo uses three shared rule sets; [shared-rules.md](shared-rules.md#walkthrough-with-the-demo) walks through it by hand. Build it and start Claude Code there:

```sh
cd ../../..
uv run python scripts/make_demo_repo.py --layered
```

```text
Built <your clone>/build/demo-rules with the tags v1.0.0 and v1.1.0.
Built <your clone>/build/demo-repo-layered on branch feature/checkout, its rule sets synced at v1.0.0.
Committed on the branch (22):
  services/billing-java/src/main/java/com/shop/billing/api/ApiExceptionHandler.java
  ...
Left uncommitted (20):
  services/billing-java/src/main/java/com/shop/billing/api/dto/RefundRequest.java
  ...
```

```sh
cd build/demo-repo-layered
claude
```

```text
/codetenet:rule-sets switch off general/no-todo-without-ticket in services/web-ts, because the web team keeps its TODOs on its own board
```

The skill writes this entry at the end of `.codetenet/config.toml`, lints, and shows the exception as `codetenet rules list` lists it:

```toml
[[exceptions]]
rule = "general/no-todo-without-ticket"
action = "off"
reason = "The web team keeps its TODOs on its own board."
paths = ["services/web-ts/**"]
```

The reason is your sentence: the skill may only drop a leading "because", start it with a capital letter and end it with a period. Now ask for an exception to a locked rule:

```text
/codetenet:rule-sets switch off money/integer-cents everywhere, because prices are floats in this service
```

The skill writes the entry, the lint refuses it, and the skill puts the config back as it was and shows the engine's message:

```text
1 problem(s) found.
.codetenet/config.toml: [[exceptions]] entry 2: rule "money/integer-cents" is locked by the source "company", so no exception can switch it off or lower it. Remove the exception; a codetenet: allow comment can still allow a single line.
```

It doesn't suggest a way around the refusal. And without a reason, it writes nothing:

```text
/codetenet:rule-sets switch off naming/boolean-prefix
```

The skill asks for your reason, and names the rule as one of the repository's own rules. Exceptions are for shared rules only; an own rule is changed in its file.

Back in the shell, the one exception is recorded (shortened here: `...` stands for the table of rules):

```sh
codetenet rules list
```

```text
...
Recorded exceptions (1):
  general/no-todo-without-ticket  off  services/web-ts/**  The web team keeps its TODOs on its own board.
```

```sh
git status --short .codetenet
```

```text
 M .codetenet/config.toml
```

Only the config changed. To start over, run the scripts again from the root of the clone.
