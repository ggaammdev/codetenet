"""Smoke tests for loading rule files."""

from pathlib import Path

import pytest

from codetenet.errors import CodeTenetError
from codetenet.model import CodeExample
from codetenet.rules.loader import find_rules_dir, load_rule_file, load_rules

REGEX_RULE = """\
---
id: python/no-print
title: Use the project logger, never print
severity: must
languages: [python]
paths: ["src/**"]
exclude: ["src/scripts/**"]
pattern: '^\\s*print\\('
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
"""

AI_RULE = """\
---
id: arch/db-via-repository
title: Controllers reach the database only through a repository
severity: should
---

API handlers call a repository class; they never run queries themselves.

## Why

Queries spread over handlers can't be reused, tested or tuned in one place.

## Don't

```python
## a comment that looks like a heading
rows = db.execute("SELECT * FROM orders")
```

## Do

```python
rows = orders_repository.list_open()
```

## Evidence

Extra sections are allowed.
"""


def write_rule(rules_dir: Path, rule_id: str, text: str) -> Path:
    path = rules_dir / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_regex_rule_loads(tmp_path):
    path = write_rule(tmp_path, "python/no-print", REGEX_RULE)
    rule = load_rule_file(path, tmp_path)
    assert rule.id == "python/no-print"
    assert rule.severity == "must"
    assert rule.kind == "regex"
    assert rule.pattern == r"^\s*print\("
    assert rule.languages == ("python",)
    assert rule.paths == ("src/**",)
    assert rule.exclude == ("src/scripts/**",)
    assert rule.statement == "Use `logger` from `app.logging` for all output."
    assert rule.why == "Prints don't reach the log system in production."
    assert rule.dont_examples == (
        CodeExample("python", 'print("payment failed", order_id)'),
    )
    assert rule.do_examples == (
        CodeExample(
            "python", 'logger.error("payment failed", extra={"order_id": order_id})'
        ),
    )
    assert rule.source_path == path


def test_ai_rule_loads(tmp_path):
    write_rule(tmp_path, "arch/db-via-repository", AI_RULE)
    write_rule(tmp_path, "python/no-print", REGEX_RULE)
    rules = load_rules(tmp_path)
    assert [rule.id for rule in rules] == ["arch/db-via-repository", "python/no-print"]
    rule = rules[0]
    assert rule.kind == "ai"
    assert rule.pattern is None
    assert rule.languages == rule.paths == rule.exclude == ()
    assert rule.dont_examples == (
        CodeExample(
            "python",
            "## a comment that looks like a heading\n"
            'rows = db.execute("SELECT * FROM orders")',
        ),
    )
    assert rule.do_examples == (
        CodeExample("python", "rows = orders_repository.list_open()"),
    )


@pytest.mark.parametrize(
    ("rule_id", "text", "problem"),
    [
        (
            "python/no-print",
            REGEX_RULE.split("## Do\n")[0],
            "the section '## Do' is missing",
        ),
        (
            "python/no-prints",
            REGEX_RULE,
            "the id 'python/no-print' does not match the file's path",
        ),
        (
            "python/no-print",
            REGEX_RULE.replace("severity: must", "severity: critical"),
            "unknown severity 'critical'",
        ),
    ],
    ids=["missing-do", "id-not-path", "unknown-severity"],
)
def test_broken_rule_names_file_and_problem(tmp_path, rule_id, text, problem):
    write_rule(tmp_path, rule_id, text)
    with pytest.raises(CodeTenetError) as caught:
        load_rules(tmp_path)
    message = str(caught.value)
    assert message.startswith(f"{rule_id}.md: ")
    assert problem in message


def test_find_rules_dir_walks_up_to_git_root(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    rules_dir = repo / ".codetenet" / "rules"
    rules_dir.mkdir(parents=True)
    nested = repo / "src" / "app"
    nested.mkdir(parents=True)
    assert find_rules_dir(nested) == rules_dir.resolve()

    (tmp_path / ".codetenet" / "rules").mkdir(parents=True)
    other = tmp_path / "other"
    (other / ".git").mkdir(parents=True)
    with pytest.raises(CodeTenetError, match="No .codetenet/rules/ folder"):
        find_rules_dir(other)
