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

Proposed rules wait in `.codetenet/proposed/`, laid out the same way, and checks don't use them. The `/codetenet:propose-rules` skill in Claude Code drafts them from the repository's own code, each with an `## Evidence` section that lists files that follow the rule. `codetenet rules accept <rule-id>...` (or `--all`) lints them and moves them to `.codetenet/rules/`; it moves nothing if a rule fails lint or a rule with the same ID already exists. `codetenet rules reject <rule-id>...` deletes drafts.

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

Other header fields are not allowed, so a misspelt field name is reported instead of silently ignored. Write lists in YAML list syntax, for example `languages: [python, java]`.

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

**AI rules** have no `pattern`. Claude reads the changed code together with the rule's statement, reason and examples and reports the lines that break it. Use them for rules that need judgement, such as architecture, naming or error handling. [writing-rules.md](writing-rules.md#regex-or-ai) has more on choosing between the two.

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
