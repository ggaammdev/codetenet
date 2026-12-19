"""Smoke tests for drafts in a rule set: `rules accept --rule-set`,
`rules reject --rule-set`, `rules list --rule-set`, and that `rules lint
--rule-set` and `rules sync` leave a rule set's `proposed/` folder out."""

import json
import shutil
from pathlib import Path

import pytest
from test_lint import NO_MATCH
from test_loader import AI_RULE, REGEX_RULE, write_rule
from test_sync import COMPANY, git, write_config

from codetenet.cli import main

BILLING_RULE = AI_RULE.replace("arch/db-via-repository", "billing/refunds")


def make_rule_set(folder: Path, manifest: str | None = "") -> Path:
    """A rule set with one accepted AI rule; ``None`` leaves out the manifest."""
    folder.mkdir(parents=True)
    if manifest is not None:
        (folder / "codetenet-ruleset.toml").write_text(manifest, encoding="utf-8")
    write_rule(folder / "rules", "arch/db-via-repository", AI_RULE)
    return folder


@pytest.fixture
def rules_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A rules repository (it has a .git entry) that is the current folder,
    with the rule set team/."""
    (tmp_path / ".git").mkdir()
    make_rule_set(tmp_path / "team")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def tree(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_accept_moves_lint_clean_drafts_into_the_rule_set(rules_repo, capsys):
    proposed = rules_repo / "team" / "proposed"
    write_rule(proposed, "python/no-print", REGEX_RULE)
    write_rule(proposed, "billing/refunds", BILLING_RULE)
    assert main(["rules", "accept", "--rule-set", "team", "--all"]) == 0
    assert capsys.readouterr().out == (
        "Accepted billing/refunds: moved to team/rules/billing/refunds.md\n"
        "Accepted python/no-print: moved to team/rules/python/no-print.md\n"
        "Accepted 2 rule(s).\n"
    )
    rules = rules_repo / "team" / "rules"
    assert (rules / "python" / "no-print.md").read_text(encoding="utf-8") == (
        REGEX_RULE
    )
    assert (rules / "billing" / "refunds.md").is_file()
    assert proposed.is_dir() and not any(proposed.iterdir())
    assert main(["rules", "lint", "--rule-set", "team"]) == 0


def test_accept_refuses_all_or_nothing(rules_repo, capsys):
    proposed = rules_repo / "team" / "proposed"
    write_rule(proposed, "billing/refunds", BILLING_RULE)
    write_rule(proposed, "python/no-print", NO_MATCH)
    write_rule(proposed, "arch/db-via-repository", AI_RULE)
    before = tree(rules_repo / "team")
    assert main(["rules", "accept", "--rule-set", "team", "--all"]) == 2
    error = capsys.readouterr().err
    assert "Nothing was accepted." in error
    assert "codetenet rules accept --rule-set team again" in error
    assert "team/proposed/python/no-print.md: the pattern 'console\\.log'" in error
    assert (
        "team/proposed/arch/db-via-repository.md: a rule with the id "
        "'arch/db-via-repository' already exists in "
        "team/rules/arch/db-via-repository.md." in error
    )
    assert "billing/refunds" not in error
    assert tree(rules_repo / "team") == before


def test_accept_and_reject_need_the_manifest(rules_repo, capsys):
    bare = make_rule_set(rules_repo / "bare", manifest=None)
    write_rule(bare / "proposed", "billing/refunds", BILLING_RULE)
    before = tree(bare)
    for command in ("accept", "reject"):
        assert main(["rules", command, "--rule-set", "bare", "--all"]) == 2
        assert (
            "bare/codetenet-ruleset.toml: the rule set's manifest is missing. Create "
            "this file next to the rules/ folder; it may be empty."
        ) in capsys.readouterr().err
    assert tree(bare) == before


def test_accept_without_drafts_names_the_skills_that_draft_them(rules_repo, capsys):
    assert main(["rules", "accept", "--rule-set", "team", "--all"]) == 2
    assert (
        "Draft some with codetenet:add-rule --rule-set team or "
        "codetenet:propose-rules --rule-set team --repo PATH --repo PATH "
        "in Claude Code or Codex."
    ) in capsys.readouterr().err


def test_reject_deletes_drafts(rules_repo, capsys):
    proposed = rules_repo / "team" / "proposed"
    write_rule(proposed, "python/no-print", NO_MATCH)
    write_rule(proposed, "billing/refunds", BILLING_RULE)
    args = ["rules", "reject", "--rule-set", "team"]
    assert main([*args, "python/no-print", "python/unknown"]) == 2
    assert "codetenet rules list --rules-dir team/proposed" in capsys.readouterr().err
    assert (proposed / "python" / "no-print.md").is_file()
    assert main([*args, "python/no-print"]) == 0
    assert capsys.readouterr().out == (
        "Rejected python/no-print: deleted team/proposed/python/no-print.md\n"
        "Rejected 1 rule(s).\n"
    )
    assert main([*args, "--all"]) == 0
    assert not any(proposed.iterdir())
    assert (rules_repo / "team" / "rules" / "arch" / "db-via-repository.md").is_file()
    assert main(args) == 2
    assert "or pass --all to reject every one" in capsys.readouterr().err


def test_list_shows_two_rule_sets_with_the_locked_rules_marked(rules_repo, capsys):
    company = make_rule_set(rules_repo / "company", 'locked = ["python/*"]\n')
    write_rule(company / "rules", "python/no-print", REGEX_RULE)
    write_rule(rules_repo / "team" / "proposed", "billing/refunds", BILLING_RULE)
    args = ["rules", "list", "--rule-set", "company", "--rule-set", "team"]
    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == [
        "ID", "TITLE", "SEVERITY", "KIND", "RULE", "SET", "SCOPE"
    ]  # fmt: skip
    assert [line.split("  ")[0] for line in lines[1:]] == [
        "arch/db-via-repository",
        "python/no-print",
        "arch/db-via-repository",
    ]
    assert "  company           " in lines[1]
    assert "  company (locked)  languages: python" in lines[2]
    assert "  team              everywhere" in lines[3]

    assert main([*args, "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [(rule["rule_set"], rule["id"], rule["locked"]) for rule in listed] == [
        ("company", "arch/db-via-repository", False),
        ("company", "python/no-print", True),
        ("team", "arch/db-via-repository", False),
    ]


def test_lint_reads_no_drafts(rules_repo, capsys):
    write_rule(rules_repo / "team" / "proposed", "python/no-print", NO_MATCH)
    (rules_repo / "team" / "proposed" / "notes.md").write_text("x", encoding="utf-8")
    assert main(["rules", "lint", "--rule-set", "team"]) == 0
    assert capsys.readouterr().out == "1 rules in 1 rule set(s), no problems.\n"


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_sync_copies_no_drafts(tmp_path, monkeypatch, capsys):
    rules = tmp_path / "rules"
    company = make_rule_set(rules / "company")
    write_rule(company / "proposed", "python/no-print", NO_MATCH)
    git(rules, "init", "--quiet", "--initial-branch=main")
    git(rules, "add", "--all")
    git(rules, "commit", "--quiet", "--no-verify", "-m", "Rules and a draft")
    git(rules, "tag", "v1.0.0")
    code = tmp_path / "code"
    code.mkdir()
    git(code, "init", "--quiet")
    write_config(code, COMPANY)
    monkeypatch.chdir(code)
    assert main(["rules", "sync"]) == 0
    assert capsys.readouterr().out == "company: v1.0.0, 1 rule\n"
    copy = code / ".codetenet" / "shared" / "company"
    assert sorted(tree(copy)) == [
        "codetenet-ruleset.toml",
        "rules/arch/db-via-repository.md",
    ]
    lock = json.loads((code / ".codetenet" / "rules.lock").read_text("utf-8"))
    assert lock["sources"][0]["files"] == 2
    assert main(["rules", "lint"]) == 0
