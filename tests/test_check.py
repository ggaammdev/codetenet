"""Smoke tests for ``codetenet check``: regex rules, allowed exceptions, report."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from codetenet.checking.report import TRIM_MARK, suggested_fix
from codetenet.checking.suppress import parse_allow_comments
from codetenet.cli import main
from codetenet.model import CodeExample

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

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
pattern: '{pattern}'
---

{title}.

## Why

A reason.

## Don't

```python
{dont}
```

## Do

```python
{do}
```
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *GIT_SETTINGS, *args], cwd=repo, capture_output=True, check=True
    )


def write(repo: Path, path: str, lines: list[str]) -> None:
    full = repo / path
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes("".join(f"{line}\n" for line in lines).encode("utf-8"))


def add_rule(repo: Path, rule_id: str, severity: str, pattern: str) -> None:
    dont, do = {
        "python/no-print": ('print("x")', 'logger.info("x")'),
        "python/no-eval": ("eval(text)", "int(text)"),
    }[rule_id]
    (repo / ".codetenet" / "rules" / f"{rule_id}.md").parent.mkdir(
        parents=True, exist_ok=True
    )
    (repo / ".codetenet" / "rules" / f"{rule_id}.md").write_text(
        RULE.format(
            rule_id=rule_id,
            title=rule_id,
            severity=severity,
            pattern=pattern,
            dont=dont,
            do=do,
        ),
        encoding="utf-8",
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """``main`` with an old print, and a feature branch that adds code."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "--initial-branch=main")
    write(repo, "app.py", ["def old():", '    print("old violation")', ""])
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--no-verify", "-m", "base")
    git(repo, "checkout", "--quiet", "-b", "feature")
    monkeypatch.chdir(repo)
    return repo


def check_json(capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    code = main(["check", "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_must_violation_exits_1(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "new.py", ["def new():", '    print("new")'])
    code, report = check_json(capsys)
    assert code == 1
    assert [(f["rule_id"], f["file"], f["line"]) for f in report["findings"]] == [
        ("python/no-print", "new.py", 2)
    ]
    finding = report["findings"][0]
    assert finding["quote"] == 'print("new")'
    assert finding["source"] == "regex"
    assert finding["severity"] == "must"
    assert report["summary"]["must"] == 1
    assert report["summary"]["by_rule"] == {"python/no-print": 1}


def test_report_lists_the_changed_files_no_rule_was_checked_on(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "new.py", ["def new():", "    return 1"])
    write(repo, "README.md", ["# Notes"])
    code, report = check_json(capsys)
    assert code == 0
    assert report["summary"]["files_checked"] == 2
    assert report["summary"]["files_with_rules"] == 1
    assert report["files_without_rules"] == ["README.md"]
    main(["check"])
    text = capsys.readouterr().out
    assert text.startswith("No rule was checked on 1 changed file(s):\n  README.md\n")
    assert (
        "No violations found. 1 of 2 changed file(s) checked against 1 rule(s)." in text
    )


def test_files_without_rules_list_code_files_first(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "Alpha.md", ["# Notes"])
    write(repo, "Zeta.java", ["class Zeta {}"])
    _code, report = check_json(capsys)
    assert report["files_without_rules"] == ["Zeta.java", "Alpha.md"]


def test_finding_carries_the_rules_do_example_as_suggested_fix(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "new.py", ["def new():", '    print("new")'])
    _code, report = check_json(capsys)
    assert report["findings"][0]["suggested_fix"] == {
        "language": "python",
        "code": 'logger.info("x")',
    }
    main(["check"])
    text = capsys.readouterr().out
    assert '         Suggested fix:\n           logger.info("x")\n' in text


def test_suggested_fix_prefers_the_files_language_and_is_trimmed():
    long_python = "\n".join(f"step_{n}()" for n in range(1, 13))
    examples = (
        CodeExample("python", f"\n{long_python}\n"),
        CodeExample("ts", "    stepOne();\n    stepTwo();"),
    )
    assert suggested_fix(examples, "typescript") == CodeExample(
        "ts", "stepOne();\nstepTwo();"
    )
    fix = suggested_fix(examples, "java")
    assert fix is not None
    assert fix.language == "python"
    assert fix.code.split("\n") == [f"step_{n}()" for n in range(1, 8)] + [TRIM_MARK]
    assert suggested_fix((), "python") is None


def test_only_should_violations_exit_0(repo, capsys):
    add_rule(repo, "python/no-eval", "should", r"\beval\(")
    write(repo, "new.py", ["value = eval(text)"])
    code, report = check_json(capsys)
    assert code == 0
    assert report["summary"]["should"] == 1
    assert main(["check"]) == 0
    assert "1 finding(s) in 1 file(s): 0 must, 1 should." in capsys.readouterr().out


def test_allow_comment_silences_a_finding_and_is_listed(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(
        repo,
        "new.py",
        [
            "def table(rows):",
            "    # codetenet: allow python/no-print operators read this table",
            "    print(rows)",
            '    print("same line")  # codetenet: allow python/no-print a CLI',
            "    rows.clear()",
            '    print("no reason")  # codetenet: allow python/no-print',
        ],
    )
    code, report = check_json(capsys)
    assert code == 1
    assert [f["line"] for f in report["findings"]] == [6]
    # Listed by the comment's line; it covers that line and the one below.
    assert [(a["line"], a["reason"]) for a in report["allowed"]] == [
        (2, "operators read this table"),
        (4, "a CLI"),
    ]
    assert report["ignored_allow_comments"] == [
        {"rule_id": "python/no-print", "file": "new.py", "line": 6}
    ]
    main(["check"])
    text = capsys.readouterr().out
    assert "Allowed exceptions:" in text
    assert "new.py:6  python/no-print" in text


def test_text_report_is_utf8_whatever_the_output_encoding(repo):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "new.py", ['print("\u2192 \u4f60\u597d")'])
    result = subprocess.run(
        [sys.executable, "-m", "codetenet", "check"],
        cwd=repo,
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        check=False,
    )
    assert b"Traceback" not in result.stderr, result.stderr
    assert result.returncode == 1
    assert 'print("\u2192 \u4f60\u597d")' in result.stdout.decode("utf-8")


def test_allow_comment_in_any_comment_syntax():
    for text in [
        "x: any; // codetenet: allow typescript/no-explicit-any untyped lib",
        "/* codetenet: allow typescript/no-explicit-any untyped lib */ x: any",
        "<!-- codetenet: allow typescript/no-explicit-any untyped lib -->",
    ]:
        comments = parse_allow_comments(text)
        assert [(c.rule_id, c.reason) for c in comments] == [
            ("typescript/no-explicit-any", "untyped lib")
        ], text
    assert (
        parse_allow_comments("/* codetenet: allow python/no-print */")[0].reason == ""
    )


def test_old_violation_on_unchanged_line_is_not_reported(repo, capsys):
    add_rule(repo, "python/no-print", "must", r"(?<![\w.])print\(")
    write(repo, "app.py", ["def old():", '    print("old violation")', "x = 1"])
    code, report = check_json(capsys)
    assert code == 0
    assert report["findings"] == []
    assert report["summary"]["files_checked"] == 1


def test_no_rules_folder_is_a_friendly_exit_0(repo, capsys):
    write(repo, "new.py", ['print("new")'])
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert "run codetenet:propose-rules in Claude Code or Codex" in out
    assert "docs/rule-format.md" in out


def test_demo_reports_exactly_the_planted_regex_violations(tmp_path):
    out = tmp_path / "demo-repo"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_demo_repo.py"), "--out", out],
        capture_output=True,
        check=True,
    )
    key = json.loads((ROOT / "demo" / "expected.json").read_text(encoding="utf-8"))
    regex_rules = {
        path.relative_to(out / ".codetenet" / "rules").with_suffix("").as_posix()
        for path in (out / ".codetenet" / "rules").rglob("*.md")
        if "\npattern:" in path.read_text(encoding="utf-8")
    }
    result = subprocess.run(
        [sys.executable, "-m", "codetenet", "check", "--json"],
        cwd=out,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    report = json.loads(result.stdout)
    assert result.returncode == 1
    found = {(f["rule_id"], f["file"], f["line"]) for f in report["findings"]}
    expected = {
        (v["rule_id"], v["file"], v["line"])
        for v in key["violations"]
        if v["rule_id"] in regex_rules
    }
    assert len(regex_rules) == 4
    assert found == expected
    # Each allow comment stands on its allowed line or on the line above it.
    allowed = {(a["rule_id"], a["file"], a["line"]) for a in report["allowed"]}
    regex_allowed = [a for a in key["allowed"] if a["rule_id"] in regex_rules]
    assert len(allowed) == len(regex_allowed)
    for entry in regex_allowed:
        rule_id, file, line = entry["rule_id"], entry["file"], entry["line"]
        assert {(rule_id, file, line), (rule_id, file, line - 1)} & allowed, entry
