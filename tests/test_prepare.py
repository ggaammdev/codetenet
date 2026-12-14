"""Smoke tests for ``codetenet prepare``: batches, limits, run folders."""

import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from codetenet.change.runs import create_run_dir, new_run_id
from codetenet.checking.batches import (
    MAX_BATCH_LINES,
    MAX_BATCH_RULES,
    plan_batches,
    shown_ranges,
    split_ranges,
)
from codetenet.cli import main
from codetenet.model import ChangedFile, CodeExample, Rule


def ai_rule(rule_id: str) -> Rule:
    return Rule(
        id=rule_id,
        title=rule_id,
        severity="must",
        languages=("python",),
        paths=(),
        exclude=(),
        pattern=None,
        statement="Statement.",
        why="Reason.",
        dont_examples=(CodeExample("python", "bad()"),),
        do_examples=(CodeExample("python", "good()"),),
        source_path=Path(f"{rule_id}.md"),
    )


def changed(path: str, ranges: tuple[tuple[int, int], ...]) -> ChangedFile:
    return ChangedFile(path=path, language="python", changed_lines=ranges)


def test_batches_split_at_the_line_limit():
    rules = [ai_rule(f"python/rule-{n}") for n in range(3)]
    files = [changed(f"app/m{n}.py", ((1, 300),)) for n in range(5)]
    batches = plan_batches(
        [(file, rules) for file in files], {file.path: 300 for file in files}
    )
    assert [len(batch.parts) for batch in batches] == [2, 2, 1]
    assert all(batch.code_lines <= MAX_BATCH_LINES for batch in batches)
    paths = [part.file.path for batch in batches for part in batch.parts]
    assert sorted(paths) == [file.path for file in files]
    assert [batch.batch_file for batch in batches] == [
        "batch-001.md",
        "batch-002.md",
        "batch-003.md",
    ]


def test_batches_split_at_the_rule_limit():
    rules = [ai_rule(f"python/rule-{n:02d}") for n in range(MAX_BATCH_RULES + 1)]
    files = [changed(f"app/m{n}.py", ((1, 10),)) for n in range(2)]
    batches = plan_batches(
        [(file, rules) for file in files], {file.path: 10 for file in files}
    )
    assert [len(batch.rules) for batch in batches] == [MAX_BATCH_RULES, 1]
    for batch in batches:
        assert [part.file.path for part in batch.parts] == ["app/m0.py", "app/m1.py"]
    covered = {rule.id for batch in batches for rule in batch.rules}
    assert covered == {rule.id for rule in rules}


def test_long_file_goes_as_changed_parts_with_context():
    file = changed("app/big.py", ((100, 100), (150, 151), (900, 900)))
    ranges, whole = shown_ranges(file, 1000)
    assert not whole
    assert ranges == ((70, 181), (870, 930))
    short = changed("app/small.py", ((5, 5),))
    assert shown_ranges(short, 400) == (((1, 400),), True)


def test_parts_longer_than_the_line_limit_are_split():
    assert split_ranges(((1, 500), (600, 1000)), 800) == [
        ((1, 500),),
        ((600, 1000),),
    ]
    assert split_ranges(((1, 1700),), 800) == [
        ((1, 800),),
        ((801, 1600),),
        ((1601, 1700),),
    ]


def test_old_runs_are_pruned(tmp_path):
    runs = tmp_path / ".codetenet" / ".runs"
    for day in range(1, 8):
        (runs / new_run_id(datetime(2026, 1, day, tzinfo=UTC))).mkdir(parents=True)
    (runs / "notes").mkdir()
    newest = create_run_dir(tmp_path)
    run_dirs = sorted(path.name for path in runs.iterdir() if path.is_dir())
    assert len(run_dirs) == 6  # five runs and "notes"
    assert "notes" in run_dirs
    assert newest.name in run_dirs
    assert [name[:8] for name in run_dirs[:4]] == [
        "20260104",
        "20260105",
        "20260106",
        "20260107",
    ]
    assert (runs / ".gitignore").read_text(encoding="utf-8") == "*\n"


RULE = """\
---
id: {rule_id}
title: {rule_id}
severity: must
languages: [python]
{pattern}
---

A statement.

## Why

A reason.

## Don't

```python
bad()
```

## Do

```python
good()
```
"""


def make_repo(tmp_path: Path, rules: dict[str, str | None]) -> Path:
    repo = tmp_path / "repo"
    for rule_id, pattern in rules.items():
        path = repo / ".codetenet" / "rules" / f"{rule_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        header = f"pattern: '{pattern}'" if pattern else ""
        path.write_text(
            RULE.format(rule_id=rule_id, pattern=header),
            encoding="utf-8",
        )
    (repo / "app.py").write_text("x = 1\nprint(x)\n", encoding="utf-8")
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    return repo


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_prepare_writes_a_run_folder(tmp_path, monkeypatch, capsys):
    repo = make_repo(
        tmp_path, {"python/no-print": r"(?<![\w.])print\(", "python/judge": None}
    )
    monkeypatch.chdir(repo)
    assert main(["prepare", "--paths", "app.py", "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["regex_findings"] == 1
    assert summary["ai_rules"] == 1
    run_dir = Path(summary["run_dir"])
    assert run_dir.parent.resolve() == (repo / ".codetenet" / ".runs").resolve()
    request = json.loads((run_dir / "request.json").read_text(encoding="utf-8"))
    assert request["batches"][0]["rules"] == ["python/judge"]
    assert request["batches"][0]["files"][0]["shown_lines"] == [[1, 2]]
    assert request["files"][0]["changed_lines"] == [[1, 2]]
    regex = json.loads((run_dir / "regex-findings.json").read_text(encoding="utf-8"))
    assert [(f["rule_id"], f["line"]) for f in regex] == [("python/no-print", 2)]
    batch = (run_dir / "batch-001.md").read_text(encoding="utf-8")
    assert "> 2 | print(x)" in batch
    assert "findings-001.json" in batch
    order = ["## Instructions", "### python/judge", "### app.py", "## Answer format"]
    assert [batch.index(heading) for heading in order] == sorted(
        batch.index(heading) for heading in order
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_prepare_without_ai_rules_writes_no_batch(tmp_path, monkeypatch, capsys):
    repo = make_repo(tmp_path, {"python/no-print": r"(?<![\w.])print\("})
    monkeypatch.chdir(repo)
    assert main(["prepare", "--paths", "app.py"]) == 0
    out = capsys.readouterr().out
    assert "No AI rule applies to this change, so no batch was written." in out
    run_dir = next((repo / ".codetenet" / ".runs").glob("2*"))
    assert not list(run_dir.glob("batch-*.md"))
