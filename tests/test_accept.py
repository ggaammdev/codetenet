"""Smoke tests for `codetenet rules accept` and `codetenet rules reject`."""

from dataclasses import astuple
from pathlib import Path

import pytest
from test_lint import NO_MATCH
from test_loader import AI_RULE, REGEX_RULE

from codetenet.cli import main
from codetenet.rules.loader import load_rules

EVIDENCE = """
## Evidence

Followed in:
- `src/app/payments.py`
- `src/app/orders.py`
- `src/app/refunds.py`
"""


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository root (it has a .git entry) that is the current folder."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def propose(repo: Path, rule_id: str, text: str) -> Path:
    path = repo / ".codetenet" / "proposed" / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_accept_moves_the_rule_and_ignores_its_evidence(repo, capsys):
    draft = propose(repo, "python/no-print", REGEX_RULE + EVIDENCE)
    assert main(["rules", "accept", "python/no-print"]) == 0
    accepted = repo / ".codetenet" / "rules" / "python" / "no-print.md"
    assert accepted.read_text(encoding="utf-8") == REGEX_RULE + EVIDENCE
    assert not draft.exists()
    assert not draft.parent.exists()
    out = capsys.readouterr().out
    assert "moved to .codetenet/rules/python/no-print.md" in out
    [rule] = load_rules(accepted.parent.parent)
    assert "src/app/payments.py" not in repr(astuple(rule))


def test_accept_refuses_a_rule_that_fails_lint_and_moves_nothing(repo, capsys):
    good = propose(repo, "arch/db-via-repository", AI_RULE)
    bad = propose(repo, "python/no-print", NO_MATCH)
    assert main(["rules", "accept", "--all"]) == 2
    err = capsys.readouterr().err
    assert "Nothing was accepted" in err
    assert ".codetenet/proposed/python/no-print.md: the pattern" in err
    assert good.is_file() and bad.is_file()
    assert not (repo / ".codetenet" / "rules").exists()


def test_accept_refuses_to_overwrite_an_existing_rule(repo, capsys):
    draft = propose(repo, "python/no-print", REGEX_RULE)
    existing = repo / ".codetenet" / "rules" / "python" / "no-print.md"
    existing.parent.mkdir(parents=True)
    existing.write_text(AI_RULE, encoding="utf-8")
    assert main(["rules", "accept", "python/no-print"]) == 2
    assert "already exists in .codetenet/rules/python/no-print.md" in (
        capsys.readouterr().err
    )
    assert draft.is_file()
    assert existing.read_text(encoding="utf-8") == AI_RULE


def test_accept_without_drafts_names_the_skill_in_both_tools(repo, capsys):
    assert main(["rules", "accept", "--all"]) == 2
    assert (
        "Run codetenet:propose-rules in Claude Code or Codex to draft some"
        in capsys.readouterr().err
    )
    (repo / ".codetenet" / "proposed").mkdir(parents=True)
    assert main(["rules", "accept", "--all"]) == 2
    assert (
        "holds no proposed rules. Draft some with codetenet:propose-rules in "
        "Claude Code or Codex."
    ) in capsys.readouterr().err


def test_reject_deletes_drafts_and_accept_needs_ids(repo, capsys):
    draft = propose(repo, "python/no-print", NO_MATCH)
    assert main(["rules", "reject", "python/no-print", "python/unknown"]) == 2
    assert draft.is_file()
    assert main(["rules", "reject", "python/no-print"]) == 0
    assert not draft.exists()
    assert main(["rules", "accept"]) == 2
    assert "or pass --all" in capsys.readouterr().err
