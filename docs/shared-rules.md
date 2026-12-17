# Shared rule sets

A company's coding rules don't all belong to one repository, and not every rule belongs in every repository. Rules that several of its repositories share, such as those of a division, a team or a product, live in a **rules repository** of their own, and each code repository chooses the rule sets it uses. A rule set applies only to the repositories that name it. `codetenet rules sync` copies them into the code repository, pinned to a version tag, and every check reads them from those copies, next to the repository's own rules.

To see it work first, jump to the [walkthrough with the demo](#walkthrough-with-the-demo).

In Claude Code, two skills do the setup for you: `/codetenet:propose-rule-set` drafts a rule set from a team's repositories, and `/codetenet:rule-sets` writes the entries of `.codetenet/config.toml` and a rule set's manifest, and runs the sync when you ask for it. Each section below says first how to do it with them, then how to do it by hand, which works the same way. [skills.md](skills.md) describes the skills, with a [walkthrough](skills.md#walkthrough) that drafts a rule set and uses it.

## Words

- A **rule set** is a folder with a manifest, `codetenet-ruleset.toml`, and a `rules/` folder of ordinary rule files (see [rule-format.md](rule-format.md)).
- A **rules repository** is a git repository with one or more rule sets. Its version tags, such as `v2.4.0`, are the versions of its rule sets.
- A **source** is an entry in a code repository's `.codetenet/config.toml` that names a rule set: where its rules repository is and which folder holds it.
- A **layer** is a source, or the repository's own rules in `.codetenet/rules/`, which are the layer `repository`. A repository can have any number of layers.

```text
 rules repository (git, tags v1.0.0, v1.1.0, ...)       code repository
 ───────────────────────────────────────────────       ─────────────────────────────────────────
 company/codetenet-ruleset.toml                         .codetenet/config.toml   names the sources
 company/rules/**/*.md                                  .codetenet/rules.lock    tag, commit, hash
 teams/billing/codetenet-ruleset.toml   codetenet       .codetenet/shared/company/...       copies,
 teams/billing/rules/**/*.md            rules sync      .codetenet/shared/billing-team/...  committed
                                       ───────────▶     .codetenet/rules/**/*.md            own rules
                                       (git: the only
                                        network use)
```

## Each repository chooses its rule sets

A rule set applies only to the code repositories that name it in their own `.codetenet/config.toml`. CodeTenet has no server, bot or organization setting that turns a rule set on for every repository.

- A repository without `[[sources]]` uses only its own rules in `.codetenet/rules/`.
- The repositories in a company's GitHub organization can use different rule sets, or none.
- A repository stops using a rule set by removing its `[[sources]]` entry, and any `[[exceptions]]` for its rules, and running `codetenet rules sync`, which removes the copy and its lock entry. `/codetenet:rule-sets stop using the billing-team rule set` does all of that, and shows you the removed entries and the tag, so you can use the rule set again the same way.
- [Locked rules](#locked-rules) and [recorded exceptions](#recorded-exceptions) apply only while a repository uses the rule set.

Whether a repository has to use a rule set is decided by the company, outside CodeTenet: for example, by the code owners who review changes to `.codetenet/config.toml`.

**Different rule sets for different repositories.** A company's GitHub organization holds many repositories, for different divisions, teams and products, and a rule that fits one of them can be wrong for another. Give each group a rule set of its own, and let each repository name the sets that fit it:

```text
coding-rules/                       the company's rules repository
  divisions/payments/codetenet-ruleset.toml
  divisions/payments/rules/...
  teams/mobile/codetenet-ruleset.toml
  teams/mobile/rules/...
  teams/web/codetenet-ruleset.toml
  teams/web/rules/...
```

A payments service names only the payments division's set:

```toml
[[sources]]
name = "payments"
git = "https://git.example.com/acme/coding-rules.git"
folder = "divisions/payments"
```

The payments division's mobile app names `divisions/payments` and `teams/mobile`, a web app names only `teams/web`, and a repository that needs only its own rules names none. Rule IDs must be unique across the sets a repository names, so give each set namespaces of its own. A tag covers every rule set in a rules repository, so when a division or team releases its rules on its own schedule, or its rules need their own owners and access, give it a rules repository of its own.

## Before you start

- **Everyone working in a repository with sources needs CodeTenet 0.2.0 or later**, and so does its CI. CodeTenet 0.1.0 doesn't know the new settings: its `codetenet check` and `codetenet prepare` stop with an `unknown setting(s)` error, and its `rules list` and `rules lint` quietly see only the repository's own rules. Check with `codetenet --version`, and upgrade with `uv tool upgrade codetenet` (or `pipx upgrade codetenet`).
- **The skills that write rule sets and config need CodeTenet 0.3.0 or later:** `/codetenet:add-rule`, `/codetenet:propose-rule-set` and `/codetenet:rule-sets`, for the developer who runs them. The rule sets and the config they write need only 0.2.0.
- **Only `codetenet rules sync` needs access to the rules repository.** It runs git with the machine's own git credentials, so it reaches whatever your git can reach, such as the company's internal git server. Every other command reads the committed copies only, so developers, CI and agents can check a change without access to the rules repository.
- **A rule set is instructions for the checker.** Claude reads every rule's text when it judges a batch, so a rule set from someone you don't trust could steer the check: hide findings, or ask for things that have nothing to do with checking. Add only sources you trust, control who can push tags to the rules repository, and review each rule update in its pull request like code.

## Set up a rules repository

**With Claude Code.** In a clone of the rules repository, `/codetenet:propose-rule-set` drafts a rule set from what 2 to 5 local clones of a team's repositories agree on:

```text
/codetenet:propose-rule-set --rule-set teams/billing --repo ../invoices-api --repo ../ledger-service --repo ../billing-web
```

It puts each conflict it finds between the repositories to you (it can miss one: see [the measured numbers](how-it-works.md#a-rule-set-from-three-repositories)), drafts up to 10 rules into `teams/billing/proposed/` with evidence from each repository, creates the manifest when it is missing, and lets you accept, edit or reject each draft. `/codetenet:add-rule "<what the rule says>" --rule-set teams/billing --repo ../invoices-api` adds one rule from your description. A rule set's `proposed/` folder is not part of it: `codetenet rules sync` doesn't copy it, and `codetenet rules lint --rule-set` doesn't read it. `codetenet rules accept --rule-set teams/billing <rule-id>` lints a draft and moves it to `teams/billing/rules/`; the skills run it when you accept a draft. To lock rules or set the CodeTenet version in a manifest, ask `/codetenet:rule-sets`, for example `/codetenet:rule-sets lock money/* in the rule set company`. The skills run no git: you commit, tag and push, as below.

**By hand.** A rules repository holds one rule set per folder. A rule set can also sit at the repository's root.

```text
company/
  codetenet-ruleset.toml
  rules/logging/no-personal-data.md
  rules/money/integer-cents.md
teams/billing/
  codetenet-ruleset.toml
  rules/billing/refund-needs-invoice.md
```

Rule files have the [usual format](rule-format.md). A rule's ID is its path under the rule set's `rules/` folder without `.md`, so `company/rules/money/integer-cents.md` is `money/integer-cents`. IDs must be unique across every layer a code repository uses, so give the rule sets of different owners namespaces of their own.

**The manifest.** `codetenet-ruleset.toml` must exist and may be empty:

```toml
requires_codetenet = "0.2.0"
locked = ["logging/no-personal-data", "money/*"]
```

- `requires_codetenet` (optional) is the lowest CodeTenet version that can read the rule set, as three numbers. An older engine stops and says which version is needed, which is installed, and to run `uv tool upgrade codetenet`.
- `locked` (optional) lists the rules that no code repository can switch off or lower (see [locked rules](#locked-rules)). Each entry is a rule ID or `<namespace>/*`, and must match at least one rule of the set.
- Any other setting is an error.

**Tags.** A version tag has the form `v<major>.<minor>.<patch>` or `<major>.<minor>.<patch>`, digits only, such as `v2.4.0`. Other tags are ignored. The newest tag is the one with the highest numbers. A tag covers every rule set in the repository, so tag the repository when any of its rule sets is ready to release, and push the tag:

```sh
git tag v2.4.0
git push origin v2.4.0
```

**Lint in CI.** `codetenet rules lint --rule-set DIR` (repeat it for each rule set) validates rule sets the same way `codetenet rules lint` validates a rules folder: each manifest, each rule file (including that every regex pattern matches its Don't examples and none of its Do examples), each `locked` entry, and that no rule ID is in two of the given sets. It prints `N rules in M rule set(s), no problems.` or the problems, with exit code 2. A job for the rules repository's CI, on GitHub Actions:

```yaml
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
      - uses: astral-sh/setup-uv@v10.4.2
      - run: |
          uv tool install "codetenet>=0.2.0"
          uv tool dir --bin >> "$GITHUB_PATH"
      - run: codetenet rules lint --rule-set company --rule-set teams/billing
```

Before you tag a release, try the rule sets on a few code repositories: a rule that flags correct code in one repository does it in all of them. [writing-rules.md](writing-rules.md#rules-for-many-repositories) has advice on rules for many repositories.

## Add a source to a code repository

**With Claude Code.** In the code repository, tell `/codetenet:rule-sets` which rule set to use:

```text
/codetenet:rule-sets use the rule set teams/billing from https://git.example.com/acme/coding-rules.git as billing-team, for services/billing only, and run the sync
```

It asks for anything missing (a name, the git address, the folder, and paths if the rule set applies to part of the repository), writes a `[[sources]]` entry like the second one below at the end of the config, shows you the exact entry, runs `codetenet rules sync` when you say so, runs the lint, and names the files to commit. It never guesses an address or a folder, and changes nothing else in the file.

**By hand.** Name the rule sets in `.codetenet/config.toml` at the root of the code repository, one `[[sources]]` entry each, in the order of the layers. `[[sources]]` and `[[exceptions]]` are refused in a config file below the root, because the lock and the copies live at the root; use `paths` to limit a rule set to part of the repository.

```toml
[[sources]]
name = "company"
git = "https://git.example.com/acme/coding-rules.git"
folder = "company"

[[sources]]
name = "billing-team"
git = "https://git.example.com/acme/coding-rules.git"
folder = "teams/billing"
paths = ["services/billing/**"]
```

| Setting | Required | Meaning |
|---|---|---|
| `name` | yes | The source's name: lowercase letters, digits and hyphens. Unique, and not `repository`. |
| `git` | yes | The rules repository: anything `git clone` accepts, or a folder path, absolute or relative to the code repository's root. |
| `folder` | no | The rule set's folder in the rules repository, with forward slashes. Default: the root. |
| `paths` | no | Globs in `.gitignore` syntax, relative to the code repository's root. The source's rules apply only to files that match (see [part of a monorepo](#sources-for-part-of-a-monorepo)). |

The config names no tag. Run `codetenet rules sync`, which takes each new source's newest tag, copies its rule set and pins it:

```sh
codetenet rules sync
```

It prints one line per source, for example `company: v2.4.0, 213 rules (4 locked)`, and writes:

- `.codetenet/shared/<name>/`: the copy of each source's rule set, its manifest and its rule files. Never edit a copy by hand.
- `.codetenet/rules.lock`: for each source the `git` and `folder` of the config, the `tag` and `commit` it is pinned to, and the number of files and the hash of its copy. The [rule format](rule-format.md#the-lock-file) describes it.

**Commit all of it:** `.codetenet/config.toml`, `.codetenet/rules.lock` and `.codetenet/shared/`. Then everyone who checks out the repository has the same rules at the same version, with no fetch. Checks skip everything under `.codetenet/`, so the copies are never checked as code.

The repository's own rules stay in `.codetenet/rules/`, as the last layer, `repository`; with sources, that folder may also be missing. An own rule can't have the ID of a shared rule. To see every layer, run `codetenet rules list`, which adds a `SOURCE` column, and `codetenet rules lint`, which ends with `N rules in K layer(s), no problems.`

In Claude Code, `/codetenet:check` checks a change against every layer, and `/codetenet:propose-rules` drafts only rules of the repository's own, never one that a shared rule already covers.

## Update and pin

**With Claude Code.** `/codetenet:rule-sets update every rule set` or `/codetenet:rule-sets pin billing-team to v1.1.0` runs the commands below, shows their output and the lint's, and names the files to commit.

**By hand.** `codetenet rules sync` without options changes no version. A source keeps the tag in the lock, and is fetched again only when its copy is missing or doesn't match the lock. A new source, or one whose `git` or `folder` changed, takes its newest tag. A source that the config no longer names loses its folder and its lock entry. When everything already agrees, git is not run at all.

- **`codetenet rules sync --update`** moves every source to its newest tag; `--update company` moves only the sources named.
- **`codetenet rules sync --pin billing-team=v1.1.0`** moves one source to the tag given, newer or older. Repeat `--pin` for more sources. The pin holds: a later `rules sync` keeps that tag until `--update` moves the source again.
- **`--json`** prints the lock's content, with `changed` for each source.

Sync is all or nothing. It fetches into a temporary folder under `.codetenet/.runs/` and validates everything there: each manifest, each rule file with the checks of `rules lint`, the CodeTenet version a rule set needs, rule IDs that two layers share, and the recorded exceptions. Only then does it replace the copies and write the lock. On any problem it changes nothing, lists every problem and exits with code 2. A problem in a rule set's files is fixed in the rules repository; until then, `--pin` keeps the source at a tag that works.

An update arrives as an ordinary change to commit: the lock and the copies. Its diff shows exactly which rule texts changed, so review it like code before you merge it.

**A scheduled update.** [examples/update-rules.yml](examples/update-rules.yml) is an example GitHub Actions workflow that runs `codetenet rules sync --update` every week and by hand, and opens a pull request when something changed. It is an example to adapt, not a tested product. It needs read access to the rules repository: its comments say which secret gives it. CodeTenet has no bot and no server; the workflow runs in your CI with your credentials.

## Locked rules

**With Claude Code.** In a clone of the rules repository, `/codetenet:rule-sets lock logging/no-personal-data and money/* in the rule set company` edits the manifest's `locked` list and lints the rule set before and after. Unlocking works the same way. Code repositories get the change with the next tag they sync.

**By hand.** A rule set's manifest can lock rules with `locked`. No code repository can switch a locked rule off or lower it: an exception for it is an error. Locked rules are marked `(locked)` in `codetenet rules list`.

A `codetenet: allow <rule-id> <reason>` comment still works on a locked rule, line by line, and the report lists it with its reason. So a wrong finding never blocks a developer, and every allowed line stays visible in review.

## Recorded exceptions

A code repository can't edit a shared rule or replace it. When a shared rule doesn't fit, record an exception in `.codetenet/config.toml`.

**With Claude Code.** Name the rule and give your reason:

```text
/codetenet:rule-sets switch off naming/boolean-prefix in src/generated, because generated client code keeps the upstream names
```

The skill writes the entry below with your reason as you said it, lints the config, and shows the exception as `codetenet rules list` lists it. Without a reason it writes nothing and asks for one. It never suggests an exception and never writes a reason of its own. When the engine refuses the exception, for example for a locked rule, the skill puts the config back as it was and shows the engine's message.

**By hand.** Add an `[[exceptions]]` entry to the config:

```toml
[[exceptions]]
rule = "naming/boolean-prefix"
action = "off"
reason = "Generated client code keeps the upstream names."
paths = ["src/generated/**"]
```

| Setting | Required | Meaning |
|---|---|---|
| `rule` | yes | The ID of a shared rule that is not locked. |
| `action` | yes | `off`: the rule is not checked on the covered files. `should`: the rule's findings on the covered files are reported as `should`, so they don't fail the check; the rule must be a `must` rule. |
| `reason` | yes | Why. Shown wherever the exception is listed. |
| `paths` | no | Globs in `.gitignore` syntax. The exception covers only files that match; without `paths`, the whole repository. |

When an `off` and a `should` exception cover the same file for the same rule, `off` wins. An exception for an unknown rule, for one of the repository's own rules (change the rule file instead) or for a locked rule, `should` on a `should` rule, and a missing reason are errors with exit code 2.

Exceptions stay visible:

- **A report** lists, after the allowed exceptions, the recorded exceptions that affected that check, those whose rule would otherwise have been checked on a changed file (`codetenet check`, which checks only the regex rules, lists only theirs): `Recorded exceptions (N):`, one line each with the rule, the action, the paths (or `everywhere`) and the reason. A finding lowered by a `should` exception shows as `should`; in the JSON report it has `"lowered_from": "must"`, and the top-level `exceptions` list names the changed files each exception covered.
- **`codetenet rules list`** lists every recorded exception below its table, whether it affected a check or not.

## Sources for part of a monorepo

A source's `paths` limit its rules to part of the code repository. In a monorepo, each team's rule set can apply only to its own folders.

**With Claude Code.** Name the folders when you add the source, for example `/codetenet:rule-sets use the rule set teams/web from https://git.example.com/acme/coding-rules.git as web-team, for services/web-ts only`. The skill writes them as `paths`.

**By hand.** Add `paths` to the source:

```toml
[[sources]]
name = "web-team"
git = "https://git.example.com/acme/coding-rules.git"
folder = "teams/web"
paths = ["services/web-ts/**"]
```

A rule of that source applies to a file when its own scope matches (`languages`, `paths`, `exclude`) and the file also matches the source's `paths`. `codetenet check --explain` shows which rules apply to each changed file.

## What the engine verifies

Every command that loads rules (`check`, `prepare`, `rules list`, `rules lint`, `survey` and `rules accept`) checks the layers from local files before it uses them, and never fetches anything:

- each source of the config has a lock entry with the same `git` and `folder`;
- each copy's hash equals the lock's, so an edited, added or removed file is noticed;
- no lock entry and no folder under `.codetenet/shared/` is left without a source;
- each rule set's `requires_codetenet` allows the installed CodeTenet;
- no rule ID is in two layers (the error names both files);
- each recorded exception names a shared rule that is not locked, and `should` only a `must` rule.

Any problem stops the command with exit code 2 and a message that says what to do. With `--rules-dir DIR`, the commands load only that folder, with no layers and no exceptions.

`codetenet rules sync` runs git only for `git ls-remote` (the tags) and a shallow `git clone` of the tag, with terminal prompts off, so a missing credential fails at once instead of waiting for input. It refuses a `git` value or tag that starts with `-`, and turns git's `ext` transport off. When git fails, the message quotes git's own error and suggests running `git ls-remote <address>` by hand. It copies only the manifest and the regular `.md` files under `rules/`, never symlinks, and runs nothing from the rule set.

## When CodeTenet says the shared rules are out of sync

The copies, the lock and the config must agree. When they don't, every command that loads rules stops with a message that names the file and says to run `codetenet rules sync`, for example:

```text
codetenet: .codetenet/shared/platform/: the copy doesn't match .codetenet/rules.lock: a file in it was edited, added or removed. Copies are never edited by hand: run codetenet rules sync to restore it.
```

Run `codetenet rules sync` and commit what it changed. It brings the copies and the lock in line with the config, at the tags the lock pins: it restores an edited copy, fetches a new source, and removes what the config no longer names. A source pinned in the lock keeps its tag.

- **A copy was edited on purpose:** the change belongs in the rules repository, as a new tag, or in a recorded exception. Sync puts the copy back.
- **A merge conflict in `.codetenet/rules.lock`:** keep one side of the file, run `codetenet rules sync`, and commit the lock with the copies it wrote.
- **A rule set needs a newer CodeTenet:** run `uv tool upgrade codetenet`.

The check skill in Claude Code never runs `codetenet rules sync`: fetching rules and changing the copies is the developer's decision. When the engine says the shared rules are out of sync, the skill shows the message and stops. `/codetenet:rule-sets` shows the message too, and runs the sync only when you ask for it or say yes.

## Walkthrough with the demo

The demo builds a rules repository and a code repository that uses it, from the same 12 rules as the [five-minute demo](demo.md). You need CodeTenet 0.2.0 or later (`codetenet --version`), git, and [uv](https://docs.astral.sh/uv/). Output paths that start with `<your clone>`, and commit hashes, differ on your machine.

### 1. Build the demo

```sh
git clone https://github.com/ggaammdev/codetenet.git
cd codetenet
uv run python scripts/make_demo_repo.py --layered
```

The first time, uv sets up the project's environment before running the script. It prints:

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

- `build/demo-rules/` is the rules repository, with three rule sets: `company/` (8 rules), `platform/` (2 rules) and `teams/web/` (1 rule). It was tagged `v1.0.0`, and then `v1.1.0`, which adds one sentence to the `## Why` of `python/no-print`.
- `build/demo-repo-layered/` is the code repository: the demo's shop back end, with the three rule sets as the sources `company`, `platform` and `web-team`, synced at `v1.0.0` and committed on `main`, and one rule of its own, `naming/boolean-prefix`. The branch `feature/checkout` holds the same change as the five-minute demo, partly uncommitted.

Running the script again builds both folders from scratch.

### 2. Look at the rules repository

```sh
cd build/demo-rules
git tag
```

```text
v1.0.0
v1.1.0
```

The company's manifest locks two rules:

```sh
cat company/codetenet-ruleset.toml
```

```text
# The company's rules. No exception can switch off the locked ones.
locked = ["logging/no-personal-data", "money/*"]
```

This is the command for the rules repository's CI:

```sh
codetenet rules lint --rule-set company --rule-set platform --rule-set teams/web
```

```text
11 rules in 3 rule set(s), no problems.
```

### 3. Look at the code repository

```sh
cd ../demo-repo-layered
cat .codetenet/config.toml
```

```text
# Shared rule sets: codetenet rules sync copies them to .codetenet/shared/.

[[sources]]
name = "company"
git = "../demo-rules"
folder = "company"

[[sources]]
name = "platform"
git = "../demo-rules"
folder = "platform"

[[sources]]
name = "web-team"
git = "../demo-rules"
folder = "teams/web"
paths = ["services/web-ts/**"]
```

`git` is a folder path relative to the repository's root here; in a company it is the address of the rules repository. The web team's rules apply only to `services/web-ts/`.

```sh
codetenet rules list
```

```text
ID                                     TITLE                                                        SEVERITY  KIND   SOURCE            SCOPE
api/validate-input-at-boundary         Validate request input with a schema at the API boundary     must      ai     company           languages: python, typescript, java; paths: **/api/**, **/routes/**
arch/db-via-repository                 Only repositories talk to the database                       must      ai     company           languages: python, typescript, java; paths: services/**; exclude: **/tests/**, **/src/test/**
arch/no-business-logic-in-controllers  Keep business rules out of HTTP handlers                     should    ai     company           languages: python, typescript, java; paths: **/api/**, **/routes/**
config/no-hardcoded-urls               Service and API addresses come from configuration            should    ai     company           languages: python, typescript, javascript, java; exclude: **/tests/**, **/src/test/**, **/*.test.ts
errors/no-swallowed-errors             Never swallow a caught error                                 must      ai     company           languages: python, typescript, javascript, java
general/no-todo-without-ticket         Every TODO names a ticket                                    should    regex  company           languages: python, typescript, javascript, java
java/no-system-out                     Log through SLF4J, not System.out or System.err              must      regex  platform          languages: java; exclude: **/src/test/**
logging/no-personal-data               No personal data in logs                                     must      ai     company (locked)  languages: python, typescript, javascript, java
money/integer-cents                    Money is an integer number of cents                          must      ai     company (locked)  languages: python, typescript, javascript, java; exclude: **/tests/**, **/src/test/**
naming/boolean-prefix                  Boolean names start with is, has, can, should, was or needs  should    ai     repository        languages: python, typescript, javascript, java
python/no-print                        Use the logger, never print                                  must      regex  platform          languages: python; exclude: **/tests/**
typescript/no-explicit-any             No explicit any type                                         must      regex  web-team          languages: typescript
```

```sh
codetenet rules lint
```

```text
12 rules in 4 layer(s), no problems.
```

`.codetenet/rules.lock` pins each source. The commits differ on your machine, because the script creates the rules repository afresh; the hashes don't:

```sh
cat .codetenet/rules.lock
```

```text
{
  "version": 1,
  "sources": [
    {
      "name": "company",
      "git": "../demo-rules",
      "folder": "company",
      "tag": "v1.0.0",
      "commit": "<commit>",
      "files": 9,
      "hash": "sha256:1e1c80008d765c9e8ade73e31cae239a1e326751e4bbed839e0b3f0bd7412913"
    },
    {
      "name": "platform",
      "git": "../demo-rules",
      "folder": "platform",
      "tag": "v1.0.0",
      "commit": "<commit>",
      "files": 3,
      "hash": "sha256:d924aa6566e6ef6e5af69978f6f82720e142c70d396c939658449e5f83b35ec8"
    },
    {
      "name": "web-team",
      "git": "../demo-rules",
      "folder": "teams/web",
      "tag": "v1.0.0",
      "commit": "<commit>",
      "files": 2,
      "hash": "sha256:76e25e7215f83c16c3f0a964f4214f5fc3de8d10c8fc661031b6bb46ee39c20e"
    }
  ]
}
```

### 4. Check the change

```sh
codetenet check
```

The report has the same 9 regex findings as step 4 of the [five-minute demo](demo.md#4-check-the-regex-rules), each marked with its source, and ends with the rule sets and their tags (shortened here: `...` stands for the findings in between):

```text
services/billing-java/src/main/java/com/shop/billing/service/InvoiceService.java
     87  must    java/no-system-out  Log through SLF4J, not System.out or System.err [platform]
         System.out.println("Invoice " + invoiceId + " refunded so far: " + refundedCents + " cents");
         Suggested fix:
           log.info("Invoice {} paid", invoice.id());
           log.error("Ledger call failed for invoice {}", invoice.id(), e);
...
Allowed exceptions:
  services/orders-py/app/cli/reconcile_refunds.py:42  python/no-print  operators read this table in the terminal
  services/web-ts/src/clients/paymentsClient.ts:53  typescript/no-explicit-any  payprovider-webhooks ships without type definitions

9 finding(s) in 7 file(s): 6 must, 3 should. 42 of 42 changed file(s) checked against 4 rule(s). 2 allowed exception(s).
Rule sets: company v1.0.0, platform v1.0.0, web-team v1.0.0.
8 AI rule(s) also apply to this change; run /codetenet:check in Claude Code to check them too.
```

The exit code is 1, because there are `must` findings. Nothing was fetched: the check read the committed copies.

### 5. Edit a copy

Change a copy by hand, for example by adding a line to the platform team's `python/no-print` (or change any word of it in an editor):

```sh
echo "Print only in scripts." >> .codetenet/shared/platform/rules/python/no-print.md
codetenet check
```

```text
codetenet: .codetenet/shared/platform/: the copy doesn't match .codetenet/rules.lock: a file in it was edited, added or removed. Copies are never edited by hand: run codetenet rules sync to restore it.
```

Every command that loads rules stops like this, with exit code 2. Sync restores the copy at its pinned tag and leaves the others alone:

```sh
codetenet rules sync
```

```text
company: v1.0.0, unchanged
platform: v1.0.0, copy restored, 2 rules
web-team: v1.0.0, unchanged
```

### 6. Update and pin

The rules repository has a newer tag, `v1.1.0`. Move every source to it:

```sh
codetenet rules sync --update
```

```text
company: v1.0.0 to v1.1.0, 8 rules (2 locked)
platform: v1.0.0 to v1.1.0, 2 rules
web-team: v1.0.0 to v1.1.0, 1 rule
```

Only the lock changed, and the one rule file that differs between the two tags:

```sh
git status --short .codetenet
```

```text
 M .codetenet/rules.lock
 M .codetenet/shared/platform/rules/python/no-print.md
```

```sh
git diff .codetenet/shared
```

```text
diff --git a/.codetenet/shared/platform/rules/python/no-print.md b/.codetenet/shared/platform/rules/python/no-print.md
index 772330a..f197aa9 100644
--- a/.codetenet/shared/platform/rules/python/no-print.md
+++ b/.codetenet/shared/platform/rules/python/no-print.md
@@ -11,7 +11,7 @@ Write output through the module's `logger` (`logging.getLogger(__name__)`), neve
 
 ## Why
 
-`print()` writes to standard output, which our services don't collect: the text is lost in production, has no level, no timestamp and no order or request ID, and can't be searched. Methods of our own that merely have "print" in their name (for example `print_return_label()`) are not the built-in `print()` and are fine.
+`print()` writes to standard output, which our services don't collect: the text is lost in production, has no level, no timestamp and no order or request ID, and can't be searched. With the logger, operations can also turn a module's output up or down in the settings, without a change to the code. Methods of our own that merely have "print" in their name (for example `print_return_label()`) are not the built-in `print()` and are fine.
 
 ## Don't
 
```

This is the diff a reviewer sees in the pull request of an update. Now hold the platform rules at the older tag:

```sh
codetenet rules sync --pin platform=v1.0.0
```

```text
company: v1.1.0, unchanged
platform: v1.1.0 to v1.0.0, 2 rules
web-team: v1.1.0, unchanged
```

The pin holds: a plain `codetenet rules sync` keeps every source at the tag in the lock.

```sh
codetenet rules sync
```

```text
company: v1.1.0, unchanged
platform: v1.0.0, unchanged
web-team: v1.1.0, unchanged
```

In a real repository, you would now commit `.codetenet/rules.lock` and `.codetenet/shared/`.

### 7. Record exceptions

Add these two exceptions to the end of `.codetenet/config.toml`:

```toml
[[exceptions]]
rule = "general/no-todo-without-ticket"
action = "off"
reason = "The web team keeps its TODOs on its own board."
paths = ["services/web-ts/**"]

[[exceptions]]
rule = "java/no-system-out"
action = "should"
reason = "Billing moves to SLF4J this quarter."
paths = ["services/billing-java/**"]
```

```sh
codetenet check
```

The TODO finding in `services/web-ts/` is gone, the two `java/no-system-out` findings are now `should`, and the report lists both exceptions (shortened here):

```text
services/billing-java/src/main/java/com/shop/billing/service/InvoiceService.java
     87  should  java/no-system-out  Log through SLF4J, not System.out or System.err [platform]
         System.out.println("Invoice " + invoiceId + " refunded so far: " + refundedCents + " cents");
         Suggested fix:
           log.info("Invoice {} paid", invoice.id());
           log.error("Ledger call failed for invoice {}", invoice.id(), e);
...
Allowed exceptions:
  services/orders-py/app/cli/reconcile_refunds.py:42  python/no-print  operators read this table in the terminal
  services/web-ts/src/clients/paymentsClient.ts:53  typescript/no-explicit-any  payprovider-webhooks ships without type definitions

Recorded exceptions (2):
  general/no-todo-without-ticket  off  services/web-ts/**  The web team keeps its TODOs on its own board.
  java/no-system-out  should  services/billing-java/**  Billing moves to SLF4J this quarter.

8 finding(s) in 6 file(s): 4 must, 4 should. 42 of 42 changed file(s) checked against 4 rule(s). 2 allowed exception(s).
Rule sets: company v1.1.0, platform v1.0.0, web-team v1.1.0.
8 AI rule(s) also apply to this change; run /codetenet:check in Claude Code to check them too.
```

`codetenet rules list` lists them below its table:

```text
Recorded exceptions (2):
  general/no-todo-without-ticket  off  services/web-ts/**  The web team keeps its TODOs on its own board.
  java/no-system-out  should  services/billing-java/**  Billing moves to SLF4J this quarter.
```

A locked rule takes no exception. Add this one too:

```toml
[[exceptions]]
rule = "money/integer-cents"
action = "off"
reason = "Prices are floats in this service."
```

```sh
codetenet check
```

```text
codetenet: .codetenet/config.toml: [[exceptions]] entry 3: rule "money/integer-cents" is locked by the source "company", so no exception can switch it off or lower it. Remove the exception; a codetenet: allow comment can still allow a single line.
```

Remove that third exception again; `codetenet rules lint` then says `12 rules in 4 layer(s), no problems.`

### 8. Run the full check in Claude Code

Still in `build/demo-repo-layered/`, start Claude Code with the plugin installed (or with `claude --plugin-dir ../../plugin` to load it from the clone) and type:

```text
/codetenet:check
```

The skill checks the change against all four layers. Its report holds the regex findings of step 7 and the AI findings of the 8 AI rules, as in step 5 of the [five-minute demo](demo.md#5-run-the-full-check-in-claude-code): the AI batches are the same as in the plain demo, because a batch shows each rule as its file states it. Each finding of a shared rule names its source, and the report ends with the recorded exceptions and the `Rule sets:` line, as `codetenet check` printed them. If a copy is out of sync, the skill shows the engine's message and stops.

To start over, run `uv run python scripts/make_demo_repo.py --layered` again from the root of the clone.
