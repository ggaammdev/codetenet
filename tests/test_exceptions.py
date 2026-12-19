"""Smoke tests for recorded exceptions to shared rules (``[[exceptions]]``) and
the report's rule sets, in `check`, `prepare`, `verify`, `rules list`,
`rules lint` and `rules sync`. No network: the copies and the lock are
written directly, as `rules sync` writes them."""

import json
import shutil
from pathlib import Path

import pytest
from test_layers import git, run, write_config

from codetenet.rules.sources import LockEntry, copy_hash, write_lock

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

RULE = """\
---
id: {rule_id}
title: Rule {rule_id}
severity: {severity}
{scope}
---

Statement.

## Why

A reason.

## Don't

```python
{dont}
```

## Do

```python
good()
```
"""

COMPANY = [
    ("arch/layers", "must", "layered"),
    ("money/cents", "must", "cents"),
    ("style/names", "should", "named"),
    ("arch/ai-review", "must", None),
]
SOURCE = '[[sources]]\nname = "company"\ngit = "../rules"\nfolder = "company"\n'
OFF_GEN = (
    '[[exceptions]]\nrule = "arch/layers"\naction = "off"\n'
    'reason = "Generated code."\npaths = ["gen/**"]\n'
)
SHOULD_LEGACY = (
    '[[exceptions]]\nrule = "arch/layers"\naction = "should"\n'
    'reason = "Old code."\npaths = ["legacy/**", "gen/**"]\n'
)
OFF_NOWHERE = (
    '[[exceptions]]\nrule = "style/names"\naction = "off"\n'
    'reason = "Nothing there yet."\npaths = ["nowhere/**"]\n'
)
SHOULD_AI = (
    '[[exceptions]]\nrule = "arch/ai-review"\naction = "should"\n'
    'reason = "Reviewed by hand."\n'
)
FILES = {
    "src/app.py": [
        "layered(1)",
        "cents(2)  # codetenet: allow money/cents the table is in cents",
        "named(3)",
        "flagged(4)",
    ],
    "gen/client.py": ["layered(1)", "named(2)"],
    "legacy/old.py": ["layered(1)"],
}
CHECK_TEXT = """\
gen/client.py
      2  should  style/names  Rule style/names [company]
         named(2)
         Suggested fix:
           good()

legacy/old.py
      1  should  arch/layers  Rule arch/layers [company]
         layered(1)
         Suggested fix:
           good()

src/app.py
      1  must    arch/layers  Rule arch/layers [company]
         layered(1)
         Suggested fix:
           good()
      3  should  style/names  Rule style/names [company]
         named(3)
         Suggested fix:
           good()
      4  must    naming/flags  Rule naming/flags
         flagged(4)
         Suggested fix:
           good()

Allowed exceptions:
  src/app.py:2  money/cents  the table is in cents

Recorded exceptions (2):
  arch/layers  off  gen/**  Generated code.
  arch/layers  should  legacy/**, gen/**  Old code.

5 finding(s) in 3 file(s): 2 must, 3 should. 3 of 3 changed file(s) checked \
against 4 rule(s). 1 allowed exception(s).
Rule sets: company v1.0.0.
1 AI rule(s) also apply to this change; run codetenet:check in Claude Code or \
Codex to check them too.
"""


def write_rule(rules_dir: Path, rule_id: str, severity: str, call: str | None) -> None:
    scope = f"pattern: '{call}\\('" if call else "languages: [python]"
    dont = f"{call}(x)" if call else "bad()"
    path = rules_dir / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = RULE.format(rule_id=rule_id, severity=severity, scope=scope, dont=dont)
    path.write_bytes(text.encode("utf-8"))


def write_files(repo: Path, files: dict[str, list[str]]) -> None:
    for name, lines in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes("".join(f"{line}\n" for line in lines).encode("utf-8"))


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A code repository with one empty commit, the source `company` (synced
    at v1.0.0, `money/*` locked), one rule of its own, four exceptions and
    three new files."""
    repo = tmp_path / "code"
    repo.mkdir()
    git(repo, "init", "--quiet")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Start")
    company = repo / ".codetenet" / "shared" / "company"
    company.mkdir(parents=True)
    (company / "codetenet-ruleset.toml").write_bytes(b'locked = ["money/*"]\n')
    for rule_id, severity, call in COMPANY:
        write_rule(company / "rules", rule_id, severity, call)
    write_rule(repo / ".codetenet" / "rules", "naming/flags", "must", "flagged")
    copied = copy_hash(company)
    entry = LockEntry(
        "company", "../rules", "company", "v1.0.0", "0" * 40, copied.files, copied.hash
    )
    write_lock(repo, [entry])
    write_config(repo, SOURCE + OFF_GEN + SHOULD_LEGACY + OFF_NOWHERE + SHOULD_AI)
    write_files(repo, FILES)
    monkeypatch.chdir(repo)
    return repo


def findings(report: dict) -> list[tuple]:
    return [
        (f["file"], f["line"], f["rule_id"], f["severity"], f["lowered_from"])
        for f in report["findings"]
    ]


def test_off_removes_the_rule_only_on_covered_files_and_should_lowers_it(repo, capsys):
    assert run(capsys, "rules", "lint") == (
        0,
        "5 rules in 2 layer(s), no problems.\n",
        "",
    )
    assert run(capsys, "rules", "sync")[0] == 0
    code, out, err = run(capsys, "check", "--base", "HEAD")
    assert (code, out, err) == (1, CHECK_TEXT, "")

    code, out, _err = run(capsys, "check", "--base", "HEAD", "--json")
    report = json.loads(out)
    assert code == 1
    assert findings(report) == [
        ("gen/client.py", 2, "style/names", "should", None),
        ("legacy/old.py", 1, "arch/layers", "should", "must"),
        ("src/app.py", 1, "arch/layers", "must", None),
        ("src/app.py", 3, "style/names", "should", None),
        ("src/app.py", 4, "naming/flags", "must", None),
    ]
    assert [f["rule_source"] for f in report["findings"]] == [
        *(["company"] * 4),
        "repository",
    ]
    assert report["sources"] == [
        {"name": "company", "tag": "v1.0.0", "commit": "0" * 40}
    ]
    assert report["exceptions"] == [
        {
            "rule_id": "arch/layers",
            "action": "off",
            "reason": "Generated code.",
            "paths": ["gen/**"],
            "files": ["gen/client.py"],
        },
        {
            "rule_id": "arch/layers",
            "action": "should",
            "reason": "Old code.",
            "paths": ["legacy/**", "gen/**"],
            "files": ["legacy/old.py"],
        },
    ]
    assert report["summary"]["exceptions"] == 2


def test_a_check_whose_only_must_findings_were_lowered_exits_0(repo, capsys):
    code, out, _err = run(capsys, "check", "--paths", "legacy", "--json")
    assert code == 0
    report = json.loads(out)
    assert findings(report) == [("legacy/old.py", 1, "arch/layers", "should", "must")]
    assert (report["summary"]["must"], report["summary"]["should"]) == (0, 1)


def test_an_allow_comment_on_a_locked_rule_still_works_and_is_listed(repo, capsys):
    report = json.loads(run(capsys, "check", "--base", "HEAD", "--json")[1])
    assert "money/cents" not in {f["rule_id"] for f in report["findings"]}
    assert report["allowed"] == [
        {
            "rule_id": "money/cents",
            "file": "src/app.py",
            "line": 2,
            "reason": "the table is in cents",
        }
    ]


def test_an_exception_that_covers_no_changed_file_is_only_in_rules_list(repo, capsys):
    report = json.loads(run(capsys, "check", "--base", "HEAD", "--json")[1])
    assert "style/names" not in {e["rule_id"] for e in report["exceptions"]}

    code, out, _err = run(capsys, "rules", "list")
    assert code == 0
    assert out.endswith(
        "\n\nRecorded exceptions (4):\n"
        "  arch/layers  off  gen/**  Generated code.\n"
        "  arch/layers  should  legacy/**, gen/**  Old code.\n"
        "  style/names  off  nowhere/**  Nothing there yet.\n"
        "  arch/ai-review  should  everywhere  Reviewed by hand.\n"
    )
    rules = {r["id"]: r for r in json.loads(run(capsys, "rules", "list", "--json")[1])}
    assert rules["style/names"]["exceptions"] == [
        {"action": "off", "reason": "Nothing there yet.", "paths": ["nowhere/**"]}
    ]
    assert len(rules["arch/layers"]["exceptions"]) == 2
    assert rules["naming/flags"]["exceptions"] == []


def test_verify_reports_the_same_exceptions_as_check(repo, capsys):
    """`check` lists the exceptions for the regex rules it checks; `verify`
    lists the same, plus those for AI rules, and lowers AI findings too."""
    checked = json.loads(run(capsys, "check", "--base", "HEAD", "--json")[1])
    code, out, _err = run(capsys, "prepare", "--base", "HEAD", "--json")
    assert code == 0
    run_dir = Path(json.loads(out)["run_dir"])
    batch = (run_dir / "batch-001.md").read_text(encoding="utf-8")
    # The batch shows the rule as its file states it, not lowered.
    assert (
        "### arch/ai-review\n\n- Title: Rule arch/ai-review\n- Severity: must\n"
        in batch
    )
    answer = {
        "rule_id": "arch/ai-review",
        "file": "src/app.py",
        "line": 1,
        "quote": "layered(1)",
        "explanation": "Wrong layer.",
    }
    (run_dir / "findings-001.json").write_text(json.dumps([answer]), encoding="utf-8")
    code, out, _err = run(capsys, "verify", "--run-dir", str(run_dir), "--json")
    verified = json.loads(out)
    assert code == 1
    assert verified["sources"] == checked["sources"]
    assert verified["exceptions"] == [
        *checked["exceptions"],
        {
            "rule_id": "arch/ai-review",
            "action": "should",
            "reason": "Reviewed by hand.",
            "paths": [],
            "files": ["gen/client.py", "legacy/old.py", "src/app.py"],
        },
    ]
    assert verified["summary"]["exceptions"] == 3
    assert findings(verified) == sorted(
        [*findings(checked), ("src/app.py", 1, "arch/ai-review", "should", "must")],
        key=lambda item: (item[0], item[1], item[2]),
    )
    assert verified["allowed"] == checked["allowed"]
    code, text, _err = run(capsys, "verify", "--run-dir", str(run_dir))
    assert code == 1
    assert (
        "  arch/ai-review  should  everywhere  Reviewed by hand.\n\n6 finding" in text
    )
    assert text.endswith("Rule sets: company v1.0.0.\n")


UNKNOWN = (
    'rule = "nope/missing"\naction = "off"\nreason = "R."\n',
    (
        'rule "nope/missing" is not a rule of any source. Correct the rule ID, or '
        "remove the exception."
    ),
)
OWN = (
    'rule = "naming/flags"\naction = "off"\nreason = "R."\n',
    (
        'rule "naming/flags" is one of the repository\'s own rules in '
        ".codetenet/rules/. Exceptions are only for shared rules: change the rule "
        "file itself, and remove the exception."
    ),
)
LOCKED = (
    'rule = "money/cents"\naction = "should"\nreason = "R."\n',
    (
        'rule "money/cents" is locked by the source "company", so no exception can '
        "switch it off or lower it. Remove the exception; a codetenet: allow comment "
        "can still allow a single line."
    ),
)
SHOULD_ON_SHOULD = (
    'rule = "style/names"\naction = "should"\nreason = "R."\n',
    (
        'action "should" lowers a must rule, and "style/names" is already a should '
        'rule. Remove the exception, or use action = "off".'
    ),
)
NO_REASON = ('rule = "arch/layers"\naction = "off"\n', "reason is missing. Add it")


@pytest.mark.parametrize(
    ("entry", "message"),
    [UNKNOWN, OWN, LOCKED, SHOULD_ON_SHOULD, NO_REASON],
    ids=["unknown", "own", "locked", "should-on-should", "no-reason"],
)
def test_each_invalid_exception_stops_every_command_with_what_to_do(
    repo, capsys, entry, message
):
    write_config(repo, SOURCE + "[[exceptions]]\n" + entry)
    expected = f".codetenet/config.toml: [[exceptions]] entry 1: {message}"
    for command in (
        ["rules", "sync"],
        ["rules", "lint"],
        ["rules", "list"],
        ["check", "--base", "HEAD"],
        ["prepare", "--base", "HEAD"],
    ):
        code, out, err = run(capsys, *command)
        assert code == 2, (command, out, err)
        assert expected in out + err, (command, out, err)
    assert not (repo / ".codetenet" / ".runs").exists()


PLAIN_TEXT = """\
app.py
      1  must    python/no-print  python/no-print
         print("a")
         Suggested fix:
           logger.info("a")
      3  should  python/no-eval  python/no-eval
         eval(text)
         Suggested fix:
           int(text)

Allowed exceptions:
  app.py:4  python/no-print  a command line tool

Allow comments ignored because they give no reason:
  app.py:2  python/no-eval
  Write the reason after the rule ID: codetenet: allow <rule-id> <reason>

No rule was checked on 1 changed file(s):
  notes.md

2 finding(s) in 1 file(s): 1 must, 1 should. 1 of 2 changed file(s) checked \
against 2 rule(s). 1 allowed exception(s). 1 allow comment(s) ignored.
"""


def test_without_sources_the_text_report_is_unchanged(tmp_path, monkeypatch, capsys):
    """The text of `check` and `verify` in a repository without sources is the
    text of 0.1.0: no marks, no exception section, no rule sets line."""
    repo = tmp_path / "plain"
    repo.mkdir()
    git(repo, "init", "--quiet")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Start")
    rules = repo / ".codetenet" / "rules"
    for rule_id, severity, call, do in (
        ("python/no-print", "must", "print", 'logger.info("a")'),
        ("python/no-eval", "should", "eval", "int(text)"),
    ):
        write_rule(rules, rule_id, severity, call)
        path = rules / f"{rule_id}.md"
        text = path.read_text(encoding="utf-8").replace("Rule ", "")
        text = text.replace("pattern:", "languages: [python]\npattern:")
        path.write_bytes(text.replace("good()", do).encode("utf-8"))
    write_files(
        repo,
        {
            "app.py": [
                'print("a")',
                "# codetenet: allow python/no-eval",
                "eval(text)",
                "# codetenet: allow python/no-print a command line tool",
                'print("b")',
            ],
            "notes.md": ["# Notes"],
        },
    )
    monkeypatch.chdir(repo)
    assert run(capsys, "check", "--base", "HEAD") == (1, PLAIN_TEXT, "")
    code, out, _err = run(capsys, "prepare", "--base", "HEAD", "--json")
    assert code == 0
    run_dir = json.loads(out)["run_dir"]
    assert run(capsys, "verify", "--run-dir", run_dir) == (1, PLAIN_TEXT, "")
    report = json.loads(run(capsys, "check", "--base", "HEAD", "--json")[1])
    assert (report["sources"], report["exceptions"]) == ([], [])
    assert report["summary"]["exceptions"] == 0
    assert {f["rule_source"] for f in report["findings"]} == {"repository"}
    assert {f["lowered_from"] for f in report["findings"]} == {None}
