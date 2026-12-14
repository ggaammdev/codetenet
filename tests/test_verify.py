"""Smoke tests for ``codetenet verify``, with hand-written findings files."""

import ast
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from codetenet.cli import main

SRC = Path(__file__).resolve().parent.parent / "src" / "codetenet"

GIT_SETTINGS = [
    "-c",
    "user.name=CodeTenet Test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.autocrlf=false",
]

RULE = """\
---
id: {rule_id}
title: {title}
severity: {severity}
languages: [python]
{pattern}
---

{title}.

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

BASE = ["def total(items):", "    result = 0", "    for item in items:"]
CHANGE = [
    *BASE,
    "        result += item",
    "    return result",
    "",
    "def price(cents):",
    "    value = cents / 100",
    '    print("price", value)',
    "    return value",
    "RATE = 1 / 100  # codetenet: allow python/integer-cents a display rate",
]


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *GIT_SETTINGS, *args], cwd=repo, capture_output=True, check=True
    )


def write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(f"{line}\n" for line in lines).encode("utf-8"))


def add_rule(repo: Path, rule_id: str, severity: str, pattern: str = "") -> None:
    path = repo / ".codetenet" / "rules" / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"pattern: '{pattern}'" if pattern else ""
    path.write_text(
        RULE.format(rule_id=rule_id, title=rule_id, severity=severity, pattern=header),
        encoding="utf-8",
    )


@pytest.fixture
def run_dir(tmp_path, monkeypatch, capsys) -> Path:
    """A prepared run: lines 1-3 of app.py are old, lines 4-11 are changed."""
    if shutil.which("git") is None:
        pytest.skip("needs git")
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "--initial-branch=main")
    write(repo / "app.py", BASE)
    add_rule(repo, "python/integer-cents", "must")
    add_rule(repo, "python/no-print", "should", r"(?<![\w.])print\(")
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--no-verify", "-m", "base")
    git(repo, "checkout", "--quiet", "-b", "feature")
    write(repo / "app.py", CHANGE)
    write(repo / "notes.md", ["# Notes"])
    monkeypatch.chdir(repo)
    assert main(["prepare", "--json"]) == 0
    return Path(json.loads(capsys.readouterr().out)["run_dir"])


def answer(run_dir: Path, findings: list[dict[str, object]]) -> None:
    (run_dir / "findings-001.json").write_text(json.dumps(findings), encoding="utf-8")


def cents(line: int, quote: str, rule_id: str = "python/integer-cents") -> dict:
    return {
        "rule_id": rule_id,
        "file": "app.py",
        "line": line,
        "quote": quote,
        "explanation": "Money as a float.",
    }


def verify(run_dir: Path, capsys) -> tuple[int, dict]:
    code = main(["verify", "--run-dir", str(run_dir), "--json"])
    report = json.loads(capsys.readouterr().out)
    saved = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert saved == report
    return code, report


def positions(report: dict) -> list[tuple[str, str, int]]:
    return [(f["source"], f["rule_id"], f["line"]) for f in report["findings"]]


def test_correct_finding_is_kept_and_merged_with_regex(run_dir, capsys):
    answer(run_dir, [cents(8, "value = cents / 100")])
    code, report = verify(run_dir, capsys)
    assert code == 1
    assert positions(report) == [
        ("ai", "python/integer-cents", 8),
        ("regex", "python/no-print", 9),
    ]
    finding = report["findings"][0]
    assert finding["severity"] == "must"
    assert finding["explanation"] == "Money as a float."
    for finding in report["findings"]:
        assert finding["suggested_fix"] == {"language": "python", "code": "good()"}
    assert report["summary"]["dropped"] == {}
    assert report["summary"]["files_with_rules"] == 1
    assert report["files_without_rules"] == ["notes.md"]
    assert main(["verify", "--run-dir", str(run_dir)]) == 1
    text = capsys.readouterr().out
    assert "1 must, 1 should" in text
    assert "No rule was checked on 1 changed file(s):\n  notes.md\n" in text
    assert "1 of 2 changed file(s) checked against 2 rule(s)." in text
    assert text.count("         Suggested fix:\n           good()\n") == 2


def test_wrong_line_within_3_is_corrected(run_dir, capsys):
    answer(run_dir, [cents(5, "value   =   cents / 100"), cents(8, "cents / 100")])
    code, report = verify(run_dir, capsys)
    assert code == 1
    assert positions(report)[0] == ("ai", "python/integer-cents", 8)
    assert len(report["findings"]) == 2
    assert report["summary"]["dropped"] == {"duplicate": 1}


def test_invented_quote_and_unchanged_line_are_dropped(run_dir, capsys):
    answer(
        run_dir,
        [
            cents(8, "value = cents * 100"),
            cents(4, "value = cents / 100"),
            cents(8, ""),
            cents(2, "result = 0"),
            cents(8, "value = cents / 100", rule_id="python/other"),
        ],
    )
    code, report = verify(run_dir, capsys)
    assert code == 0
    assert positions(report) == [("regex", "python/no-print", 9)]
    assert report["summary"]["dropped"] == {
        "rule or file not in batch": 1,
        "quote not found": 3,
        "not a changed line": 1,
    }


def test_allow_comment_is_listed_whether_or_not_the_ai_reports_its_line(
    run_dir, capsys
):
    allowed = [
        {
            "rule_id": "python/integer-cents",
            "file": "app.py",
            "line": 11,
            "reason": "a display rate",
        }
    ]
    for findings in ([], [cents(11, "RATE = 1 / 100")]):
        answer(run_dir, findings)
        code, report = verify(run_dir, capsys)
        assert code == 0
        assert positions(report) == [("regex", "python/no-print", 9)]
        assert report["allowed"] == allowed


def test_missing_or_broken_findings_file_exits_2(run_dir, capsys):
    assert main(["verify", "--run-dir", str(run_dir)]) == 2
    err = capsys.readouterr().err
    assert "batch-001.md has no answer" in err
    assert "findings-001.json is missing" in err
    answer(run_dir, [{"rule_id": "python/integer-cents", "line": 8}])
    assert main(["verify", "--run-dir", str(run_dir)]) == 2
    assert "the answer to batch-001.md" in capsys.readouterr().err
    assert not (run_dir / "report.json").exists()


def test_only_verify_creates_ai_findings():
    """Architecture rule 5: an AI finding reaches a report only through verify.py.

    Every ``Finding(...)`` in the engine must say ``source="regex"``, except in
    ``checking/verify.py``.
    """
    creators = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and _name(node.func) == "Finding"):
                continue
            source = next((k.value for k in node.keywords if k.arg == "source"), None)
            if not (isinstance(source, ast.Constant) and source.value == "regex"):
                creators.add(path.relative_to(SRC).as_posix())
    assert creators == {"checking/verify.py"}


def _name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None
