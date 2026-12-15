"""Smoke tests for rule sets: the manifest and `codetenet rules lint --rule-set`."""

from pathlib import Path

import pytest
from test_loader import AI_RULE, REGEX_RULE, write_rule

from codetenet import __version__
from codetenet.cli import main
from codetenet.errors import CodeTenetError
from codetenet.rules.ruleset import load_rule_set

BILLING_RULE = AI_RULE.replace("arch/db-via-repository", "billing/db-via-repository")


def make_rule_set(folder: Path, manifest: str = "") -> None:
    """Write a rule set with two rules: an AI rule and a regex rule."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "codetenet-ruleset.toml").write_text(manifest, encoding="utf-8")
    write_rule(folder / "rules", "arch/db-via-repository", AI_RULE)
    write_rule(folder / "rules", "python/no-print", REGEX_RULE)


@pytest.fixture
def rules_repo(tmp_path, monkeypatch):
    """A rules repository with the rule sets company/ and teams/billing/."""
    (tmp_path / ".git").mkdir()
    make_rule_set(
        tmp_path / "company",
        'requires_codetenet = "0.1.0"\nlocked = ["arch/*"]\n',
    )
    billing = tmp_path / "teams" / "billing"
    billing.mkdir(parents=True)
    (billing / "codetenet-ruleset.toml").write_text("", encoding="utf-8")
    write_rule(billing / "rules", "billing/db-via-repository", BILLING_RULE)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def lint(*folders: str) -> int:
    args = ["rules", "lint"]
    for folder in folders:
        args += ["--rule-set", folder]
    return main(args)


def test_rule_set_at_the_root_passes(tmp_path, monkeypatch, capsys):
    (tmp_path / ".git").mkdir()
    make_rule_set(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert lint(".") == 0
    assert capsys.readouterr().out == "2 rules in 1 rule set(s), no problems.\n"


def test_rule_sets_in_subfolders_pass(rules_repo, capsys):
    assert lint("company", "teams/billing") == 0
    assert capsys.readouterr().out == "3 rules in 2 rule set(s), no problems.\n"
    assert main(["rules", "lint", "--rule-set", "company", "--rules-dir", "x"]) == 2
    assert "not both" in capsys.readouterr().err


def test_load_rule_set_marks_source_and_locked(rules_repo):
    rules = load_rule_set(rules_repo / "company", "company")
    assert [(rule.id, rule.source, rule.locked) for rule in rules] == [
        ("arch/db-via-repository", "company", True),
        ("python/no-print", "company", False),
    ]


def _unknown_setting(repo: Path) -> None:
    (repo / "company" / "codetenet-ruleset.toml").write_text(
        "colour = 'blue'\n", encoding="utf-8"
    )


def _unmatched_lock(repo: Path) -> None:
    (repo / "company" / "codetenet-ruleset.toml").write_text(
        'locked = ["arch/*", "web/*"]\n', encoding="utf-8"
    )


def _broken_rule(repo: Path) -> None:
    write_rule(
        repo / "company" / "rules", "python/no-print", REGEX_RULE.split("## Do\n")[0]
    )


def _missing_manifest(repo: Path) -> None:
    (repo / "teams" / "billing" / "codetenet-ruleset.toml").unlink()


def _no_rule_file(repo: Path) -> None:
    (repo / "teams" / "billing" / "rules" / "billing" / "db-via-repository.md").unlink()


def _same_id_twice(repo: Path) -> None:
    write_rule(repo / "teams" / "billing" / "rules", "python/no-print", REGEX_RULE)


@pytest.mark.parametrize(
    ("break_it", "expected"),
    [
        (
            _unknown_setting,
            "company/codetenet-ruleset.toml: unknown setting(s) colour.",
        ),
        (
            _unmatched_lock,
            'company/codetenet-ruleset.toml: the locked entry "web/*" matches no rule',
        ),
        (
            _broken_rule,
            "company/rules/python/no-print.md: the section '## Do' is missing.",
        ),
        (
            _missing_manifest,
            "teams/billing/codetenet-ruleset.toml: the rule set's manifest is missing.",
        ),
        (
            _no_rule_file,
            "teams/billing/rules/: the rule set has no rule file.",
        ),
        (
            _same_id_twice,
            "teams/billing/rules/python/no-print.md: the id 'python/no-print' is also "
            "used by company/rules/python/no-print.md.",
        ),
    ],
)
def test_each_problem_exits_2_naming_the_file(rules_repo, capsys, break_it, expected):
    break_it(rules_repo)
    assert lint("company", "teams/billing") == 2
    assert expected in capsys.readouterr().out


def test_rule_set_for_a_newer_codetenet_says_how_to_upgrade(rules_repo, capsys):
    manifest = rules_repo / "company" / "codetenet-ruleset.toml"
    manifest.write_text('requires_codetenet = "99.0.0"\n', encoding="utf-8")
    expected = (
        "company/codetenet-ruleset.toml: this rule set needs CodeTenet 99.0.0 or "
        f"later, and {__version__} is installed. Run uv tool upgrade codetenet"
    )
    assert lint("company") == 2
    assert expected in capsys.readouterr().out
    with pytest.raises(CodeTenetError, match="uv tool upgrade codetenet"):
        load_rule_set(rules_repo / "company", "company")
