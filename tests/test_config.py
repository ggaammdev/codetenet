"""Smoke tests for reading ``.codetenet/config.toml``: sources and exceptions."""

import shutil
import subprocess
from pathlib import Path

import pytest

from codetenet.change.config import load_config
from codetenet.cli import main
from codetenet.errors import CodeTenetError
from codetenet.model import RuleException, Source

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

FULL_CONFIG = """\
base_branch = "main"
exclude = ["generated/**"]

[[sources]]
name = "company"
git = "https://git.example.com/acme/coding-rules.git"
folder = "company"

[[sources]]
name = "billing-team"
git = "../coding-rules"
folder = "teams/billing"
paths = ["services/billing/**"]

[[exceptions]]
rule = "naming/boolean-prefix"
action = "off"
reason = "Generated client code keeps the upstream names."
paths = ["src/generated/**"]

[[exceptions]]
rule = "money/rounding"
action = "should"
reason = "  Legacy reports round on purpose.  "
"""

SOURCE = '[[sources]]\nname = "company"\ngit = "https://example.com/r.git"\n'
EXCEPTION = '[[exceptions]]\nrule = "a/b"\naction = "off"\nreason = "Why."\n'

RULE = """\
---
id: python/no-print
title: No print
severity: must
pattern: 'print\\('
---

No print.

## Why

A reason.

## Don't

```python
print("x")
```

## Do

```python
log("x")
```
"""


def write_config(folder: Path, text: str) -> None:
    (folder / ".codetenet").mkdir(parents=True, exist_ok=True)
    (folder / ".codetenet" / "config.toml").write_bytes(text.encode("utf-8"))


def test_reads_sources_and_exceptions(tmp_path: Path) -> None:
    write_config(tmp_path, FULL_CONFIG)
    config = load_config(tmp_path / "sub", tmp_path)
    assert config.base_branch == "main"
    assert config.exclude == ("generated/**",)
    assert config.sources == (
        Source("company", "https://git.example.com/acme/coding-rules.git", "company"),
        Source(
            "billing-team", "../coding-rules", "teams/billing", ("services/billing/**",)
        ),
    )
    assert config.exceptions == (
        RuleException(
            "naming/boolean-prefix",
            "off",
            "Generated client code keeps the upstream names.",
            ("src/generated/**",),
        ),
        RuleException("money/rounding", "should", "Legacy reports round on purpose."),
    )
    assert config.has_shared_rules


def test_no_config_and_old_settings_have_no_shared_rules(tmp_path: Path) -> None:
    assert not load_config(tmp_path, tmp_path).has_shared_rules
    write_config(tmp_path, 'base_branch = "trunk"\n')
    config = load_config(tmp_path, tmp_path)
    assert config.base_branch == "trunk"
    assert (config.sources, config.exceptions) == ((), ())


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("colour = 1\n", "unknown setting(s) colour"),
        ('exclude = ["!"]\n', 'exclude: "!" is not a valid glob'),
        ('sources = "company"\n', "sources must be written as [[sources]]"),
        (
            SOURCE + 'branch = "main"\n',
            "[[sources]] entry 1: unknown setting(s) branch",
        ),
        (SOURCE + 'base_branch = "main"\n', "go above the first [[sources]]"),
        ('[[sources]]\ngit = "x"\n', "[[sources]] entry 1: name is missing"),
        (SOURCE.replace('"company"', '"Company"'), 'name "Company" may hold only'),
        (SOURCE.replace('"company"', '"repository"'), 'name "repository" is the'),
        (SOURCE + SOURCE, 'entries 1 and 2 both have name "company"'),
        ('[[sources]]\nname = "company"\n', "git is missing"),
        ('[[sources]]\nname = "c"\ngit = 3\n', "git must be non-empty text"),
        (SOURCE.replace("https:", "--upload-pack=x https:"), 'can\'t start with "-"'),
        (SOURCE + 'folder = "../other"\n', 'folder "../other" has a ".." part'),
        (SOURCE + 'folder = "teams\\\\billing"\n', "has a backslash"),
        (SOURCE + 'folder = "/rules"\n', 'folder "/rules" is an absolute path'),
        (SOURCE + "folder = 1\n", "folder must be text"),
        (SOURCE + 'paths = "src/**"\n', "entry 1: paths must be a list"),
        (SOURCE + "paths = []\n", "entry 1: paths must be a list"),
        (SOURCE + 'paths = ["src/**", "!"]\n', 'paths: "!" is not a valid glob'),
        (EXCEPTION + 'expires = "2027"\n', "[[exceptions]] entry 1: unknown setting"),
        (EXCEPTION.replace('rule = "a/b"\n', ""), "entry 1: rule is missing"),
        (EXCEPTION.replace('"off"', '"skip"'), 'action "skip" is unknown'),
        (EXCEPTION.replace('action = "off"\n', ""), "action is missing"),
        (EXCEPTION.replace('reason = "Why."\n', ""), "reason is missing"),
        (EXCEPTION.replace('"Why."', '"  "'), "reason must be non-empty text"),
    ],
)
def test_invalid_settings_name_the_setting(
    tmp_path: Path, text: str, message: str
) -> None:
    write_config(tmp_path, text)
    with pytest.raises(CodeTenetError, match="config.toml") as raised:
        load_config(tmp_path, tmp_path)
    assert message in str(raised.value)


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_shared_settings_stop_the_commands_for_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    rule = repo / ".codetenet" / "rules" / "python" / "no-print.md"
    rule.parent.mkdir(parents=True)
    rule.write_bytes(RULE.encode("utf-8"))
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    subprocess.run(
        ["git", *GIT_SETTINGS, "commit", "--quiet", "--allow-empty", "-m", "first"],
        cwd=repo,
        check=True,
    )
    monkeypatch.chdir(repo)
    write_config(repo, EXCEPTION)
    for command in (
        ["check", "--base", "HEAD"],
        ["prepare", "--base", "HEAD"],
        ["rules", "list"],
        ["rules", "lint"],
    ):
        assert main(command) == 2, command
        assert "need a later version of CodeTenet" in capsys.readouterr().err
    write_config(repo, SOURCE)
    assert main(["rules", "lint"]) == 2
    assert "need a later version of CodeTenet" in capsys.readouterr().err
    rules_dir = str(repo / ".codetenet" / "rules")
    assert main(["rules", "list", "--rules-dir", rules_dir]) == 0
    assert "python/no-print" in capsys.readouterr().out
