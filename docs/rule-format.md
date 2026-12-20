# Rule format

A CodeTenet rule is one Markdown file: a short statement, the reason for it, and a pair of examples, one that breaks the rule ("Don't") and one that follows it ("Do"). The examples tell the checker what to look for and the developer what a fix looks like.

This page describes the format. [writing-rules.md](writing-rules.md) explains how to write a good rule, when to use a regex, and how to have rules proposed from your code.

## Where rules live

Rules live in the repository they apply to, under `.codetenet/rules/`, one file per rule:

```
.codetenet/
  rules/
    python/no-print.md
    arch/db-via-repository.md
```

The path under `.codetenet/rules/`, without `.md`, is the rule's ID. CodeTenet finds `.codetenet/rules/` by walking up from the current folder to the root of the git repository.

Rules shared by many repositories live in rule sets of a rules repository, and `codetenet rules sync` copies them into `.codetenet/shared/`. Their files have the same format. [The settings for shared rule sets](#shared-rule-sets-config-manifest-and-lock) are at the end of this page, and [shared-rules.md](shared-rules.md) explains how to use them.

Proposed rules wait in `.codetenet/proposed/`, laid out the same way, and checks don't use them. In Claude Code or Codex, the `/codetenet:propose-rules` skill drafts them from the repository's own code, and `/codetenet:add-rule` writes one from your description, each with an `## Evidence` section that lists files that follow the rule ([skills.md](skills.md)). `codetenet rules accept <rule-id>...` (or `--all`) lints them and moves them to `.codetenet/rules/`; it moves nothing if a rule fails lint or a rule with the same ID already exists. `codetenet rules reject <rule-id>...` deletes drafts.

## The file

A rule file starts with a YAML header between two `---` lines, followed by the body.

````markdown
---
id: python/no-print
title: Use the project logger, never print
severity: must
languages: [python]
paths: ["src/**"]
exclude: ["src/scripts/**"]
pattern: '^\s*print\('
---

Use `logger` from `app.logging` for all output.

## Why

Prints don't reach the log system in production.

## Don't

```python
print("payment failed", order_id)
```

## Do

```python
logger.error("payment failed", extra={"order_id": order_id})
```
````

Files are read as UTF-8.

## Header fields

| Field | Required | Value |
|---|---|---|
| `id` | yes | `<namespace>/<slug>`, using lowercase letters, digits and hyphens. It must equal the file's path under `.codetenet/rules/` without `.md`, so `python/no-print` lives in `.codetenet/rules/python/no-print.md`. This keeps IDs unique. |
| `title` | yes | A one-line summary, shown in reports. |
| `severity` | yes | `must` or `should`. A `must` violation makes the check fail; a `should` violation is reported but doesn't. |
| `languages` | no | A list of language IDs (see below). Without it, the rule applies to every text file that `paths` matches. |
| `paths` | no | A list of globs in `.gitignore` syntax. Without it, the rule applies everywhere. |
| `exclude` | no | A list of globs in `.gitignore` syntax for files the rule never applies to. |
| `pattern` | no | A regular expression. With it, the rule is a **regex rule**; without it, an **AI rule**. |

Other header fields are not allowed, so a misspelled field name is reported instead of silently ignored. Write lists in YAML list syntax, for example `languages: [python, java]`.

A rule applies to a changed file when the file's language is in `languages`, its path matches `paths` and it matches no glob in `exclude`. Globs are matched against the file's path relative to the repository root, with forward slashes. `codetenet check --explain` shows which rules apply to each changed file, and which rules apply to nothing in the change.

### Language IDs

| Language ID | Extensions |
|---|---|
| `python` | `.py` |
| `typescript` | `.ts`, `.tsx` |
| `javascript` | `.js`, `.jsx`, `.mjs`, `.cjs` |
| `java` | `.java` |

## Body

- **The statement** comes first, between the header and the first `##` heading. Say what to do in one or two sentences.
- **`## Why`** gives the reason. It helps developers accept the rule and helps the AI judge borderline cases.
- **`## Don't`** holds at least one fenced code block with code that breaks the rule.
- **`## Do`** holds at least one fenced code block with the same code written the right way.

All three sections are required. Text around the code blocks is allowed. Other `##` sections, for example `## Evidence`, are allowed and ignored by checks.

Give each code block a language tag, such as ` ```python ` or ` ```ts `. The report shows a Do example under every finding as the suggested fix: the first one whose tag names the language of the finding's file (the language ID or a file extension, such as `typescript` or `ts`), or else the first Do example. Examples longer than 8 lines are cut to their first 7 lines and a `…` line. CodeTenet only shows the fix; it never changes the code.

## Regex rules and AI rules

**Regex rules** have a `pattern`. CodeTenet runs Python's `re.search` on each changed line, case-sensitively, and reports every line that matches. Regex rules are fast, free, and give the same answer every time, so use one whenever a regex can really decide the rule. Put the pattern in single quotes so YAML leaves backslashes alone. The pattern should match at least one line of every Don't example and no line of any Do example.

**AI rules** have no `pattern`. Claude, or Codex, reads the changed code together with the rule's statement, reason and examples and reports the lines that break it. Use them for rules that need judgment, such as architecture, naming or error handling. [writing-rules.md](writing-rules.md#regex-or-ai) has more on choosing between the two.

## Example: a regex rule

`.codetenet/rules/java/no-system-out.md`:

````markdown
---
id: java/no-system-out
title: Log through SLF4J, not System.out
severity: must
languages: [java]
exclude: ["**/src/test/**"]
pattern: 'System\.(out|err)\.print'
---

Write log output through an SLF4J `Logger`, never through `System.out` or `System.err`.

## Why

Console output bypasses log levels, formatting and shipping, so it is lost in production.

## Don't

```java
System.out.println("Order " + orderId + " shipped");
```

## Do

```java
log.info("Order {} shipped", orderId);
```
````

## Example: an AI rule

`.codetenet/rules/arch/db-via-repository.md`:

````markdown
---
id: arch/db-via-repository
title: API handlers reach the database only through a repository
severity: should
languages: [python, typescript]
paths: ["services/**/api/**"]
---

API handlers call a repository class for data. They never run database queries themselves.

## Why

Queries spread over handlers can't be reused, tested or tuned in one place, and they mix transport code with storage code.

## Don't

```python
@router.get("/orders")
def list_orders(db: Session) -> list[Order]:
    rows = db.execute("SELECT * FROM orders WHERE status = 'open'")
    return [Order(**row) for row in rows]
```

## Do

```python
@router.get("/orders")
def list_orders(orders: OrdersRepository) -> list[Order]:
    return orders.list_open()
```
````

## Allowed exceptions

When a line has a good reason to break a rule, mark it with a comment on the same line or on the line above:

```python
print(table)  # codetenet: allow python/no-print operators read this table
```

The comment names the rule ID and a reason, and works in any comment syntax (`#`, `//`, `/* */` and others). It silences only that rule, on the comment's own line and on the line below it. A comment without a reason is ignored, and the report says so.

The report lists every allow comment in the change, with its file, line, rule and reason, whether or not the rule found something there, so exceptions stay visible and the list is the same on every run. An allow comment is in the change when it stands on a changed line or on the line above one, and names a rule that was checked on the file (`codetenet check` checks only the regex rules).

## When a file is broken

CodeTenet refuses to use a broken rule file and names the file and the problem, for example:

```
python/no-print.md: unknown severity 'critical'. Use one of: must, should.
```

Run `codetenet rules lint` to check every rule file at once.

## Shared rule sets: config, manifest and lock

[shared-rules.md](shared-rules.md) explains rule sets, sources and layers, and how to set them up. These are their files, setting by setting.

### The config file

`.codetenet/config.toml` at the root of the code repository is optional. In Claude Code or Codex, `/codetenet:rule-sets` writes its `[[sources]]` and `[[exceptions]]` entries for you, in this form; writing them by hand works the same way. All its settings:

```toml
base_branch = "main"          # the base when --base is not given
exclude = ["generated/**"]    # more files to skip, in .gitignore syntax

[[sources]]
name = "company"
git = "https://git.example.com/acme/coding-rules.git"
folder = "company"

[[sources]]
name = "billing-team"
git = "https://git.example.com/acme/coding-rules.git"
folder = "teams/billing"
paths = ["services/billing/**"]

[[exceptions]]
rule = "naming/boolean-prefix"
action = "off"
reason = "Generated client code keeps the upstream names."
paths = ["src/generated/**"]
```

A `[[sources]]` entry names one rule set. The order of the entries is the order of the layers, which is used for display only.

| Setting | Required | Value |
|---|---|---|
| `name` | yes | Lowercase letters, digits and hyphens, starting with a letter or digit. Unique, and not `repository`, the name of the repository's own layer. |
| `git` | yes | The rules repository: anything `git clone` accepts, or a folder path, absolute or relative to the code repository's root. It can't start with `-`. |
| `folder` | no | The rule set's folder in the rules repository, with forward slashes, without `..` and not absolute. Default: the root. |
| `paths` | no | A non-empty list of globs in `.gitignore` syntax, relative to the code repository's root. The source's rules apply only to files that match. |

An `[[exceptions]]` entry changes how one shared rule applies in this repository.

| Setting | Required | Value |
|---|---|---|
| `rule` | yes | The ID of a shared rule that is not locked. |
| `action` | yes | `off`: the rule is not checked on the covered files. `should`: the rule's findings on the covered files are reported as `should`; the rule must be a `must` rule. |
| `reason` | yes | Non-empty text. |
| `paths` | no | A non-empty list of globs. The exception covers only files that match; without it, the whole repository. |

When an `off` and a `should` exception cover the same file for the same rule, `off` wins. Unknown settings, a repeated source name, an exception for an unknown rule, for one of the repository's own rules or for a locked rule, `should` on a `should` rule, and a missing reason are errors with exit code 2.

### The manifest

Every rule set is a folder with a manifest, `codetenet-ruleset.toml`, and a `rules/` folder of rule files in the format above. A rule's ID is its path under that `rules/` folder without `.md`. The manifest must exist and may be empty:

```toml
requires_codetenet = "0.2.0"
locked = ["logging/no-personal-data", "money/*"]
```

| Setting | Required | Value |
|---|---|---|
| `requires_codetenet` | no | The lowest CodeTenet version that can read the rule set, as three numbers. An older engine stops and says to upgrade. |
| `locked` | no | Rule IDs, or `<namespace>/*` for every rule of a namespace, that no exception can switch off or lower. Each entry must match at least one rule of the set. |

Other settings are errors. `codetenet rules lint --rule-set DIR` validates a rule set: its manifest, its rule files and its `locked` entries. In Claude Code or Codex, `/codetenet:rule-sets` sets `locked` and `requires_codetenet` for you, and `/codetenet:propose-rules --rule-set DIR` creates a missing manifest with `requires_codetenet = "0.2.0"`.

Drafts of a rule set's rules wait in `<rule set>/proposed/`, laid out like `rules/`. That folder is not part of the rule set: `codetenet rules sync` doesn't copy it, and `codetenet rules lint --rule-set` doesn't read it. `codetenet rules accept --rule-set DIR <rule-id>...` lints drafts and moves them to `DIR/rules/`, and `codetenet rules reject --rule-set DIR <rule-id>...` deletes them.

Version tags of the rules repository have the form `v<major>.<minor>.<patch>` or `<major>.<minor>.<patch>`, digits only. Other tags are ignored. The newest tag is the one with the highest numbers; with equal numbers, the one that starts with `v`. A tag covers every rule set in the repository.

### The lock file

`codetenet rules sync` writes the copies to `.codetenet/shared/<name>/` (the manifest and every regular `.md` file under the rule set's `rules/` folder, nothing else) and pins each source in `.codetenet/rules.lock`. Commit both, and never edit them by hand.

The lock is JSON, with the sources in the config's order:

```json
{
  "version": 1,
  "sources": [
    {
      "name": "company",
      "git": "https://git.example.com/acme/coding-rules.git",
      "folder": "company",
      "tag": "v2.4.0",
      "commit": "0123456789abcdef0123456789abcdef01234567",
      "files": 213,
      "hash": "sha256:<64 hex digits>"
    }
  ]
}
```

- `name`, `git` and `folder` are the source's, as the config writes them; `folder` is `""` for the root.
- `tag` and `commit` are the version the source is pinned to.
- `files` is the number of files in the copy, and `hash` the SHA-256 over all of them: for each file, in the order of their paths relative to the copy's folder, the path with forward slashes as UTF-8, a zero byte, the file's bytes with every CRLF turned into LF, and a zero byte. Line endings are normalized so that a Windows checkout gives the same hash.

Every command that loads rules compares the config, the lock and the copies, and stops with a message that says to run `codetenet rules sync` when they disagree.
