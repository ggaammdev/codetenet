"""Smoke tests for ``codetenet survey --repo``: several repositories, one run folder.

The repositories are created in the test's temporary folder from the demo's
services; nothing is fetched.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from codetenet.cli import main
from codetenet.proposing.sample import PART_MAX_LINES

ROOT = Path(__file__).resolve().parent.parent
SERVICES = ROOT / "demo" / "base" / "services"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

RULE = """\
---
id: {rule_id}
title: Rule {rule_id}
severity: must
---

Call good, never bad.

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


def git_init(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "--quiet"], cwd=folder, capture_output=True, check=True
    )
    return folder


def service_repo(parent: Path, service: str) -> Path:
    """A git repository holding one demo service under ``services/``."""
    repo = git_init(parent / service)
    shutil.copytree(SERVICES / service, repo / "services" / service)
    return repo


def write_rule(folder: Path, rule_id: str) -> None:
    path = folder / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(RULE.format(rule_id=rule_id), encoding="utf-8")


def tree(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder``, ``.git`` included, with its bytes."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def team(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two service repositories and a rules repository, the current folder."""
    service_repo(tmp_path, "orders-py")
    service_repo(tmp_path, "web-ts")
    rules = git_init(tmp_path / "rules")
    monkeypatch.chdir(rules)
    return tmp_path


def survey(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[dict, str]:
    assert main(["survey", *args, "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    return summary, Path(summary["survey_file"]).read_text(encoding="utf-8")


def test_two_repositories_give_one_run_folder_and_stay_unchanged(team, capsys):
    orders, web = team / "orders-py", team / "web-ts"
    before = {repo: tree(repo) for repo in (orders, web)}
    summary, text = survey(capsys, "--repo", "../orders-py", "--repo", str(web))
    run_dir = Path(summary["run_dir"])
    assert run_dir.parent.resolve() == (team / "rules/.codetenet/.runs").resolve()
    assert {repo: tree(repo) for repo in (orders, web)} == before
    parts = summary["sample_parts"]
    assert [part["file"] for part in parts] == [
        f"sample-{n:02d}.md" for n in range(1, len(parts) + 1)
    ]
    assert sorted(path.name for path in run_dir.iterdir()) == sorted(
        ["survey.md", *(part["file"] for part in parts)]
    )
    for repo, language in ((orders, "python"), (web, "typescript")):
        root = repo.resolve()
        assert f"## Repository `{repo.name}`\n\nPath: `{root}`." in text
        mine = [part for part in parts if part["repository"] == repo.name]
        assert mine and {part["language"] for part in mine} == {language}
        for part in mine:
            assert Path(part["repository_path"]) == root
            row = f"| `{part['file']}` | `{repo.name}` | `{root}` | {language} |"
            assert row in text
            assert 0 < part["lines"] <= PART_MAX_LINES
            part_text = Path(part["path"]).read_text(encoding="utf-8")
            assert f"from the repository `{repo.name}`" in part_text
            paths = re.findall(r"^### (\S+)$", part_text, flags=re.MULTILINE)
            assert paths and all((repo / path).is_file() for path in paths)


@pytest.mark.parametrize(
    ("case", "advice"),
    [
        ("one", "Name each with its own --repo PATH"),
        ("six", "Leave out 1"),
        ("not-git", "Pass the root folder of"),
        ("same-name", "rename the folder of one clone"),
    ],
)
def test_wrong_repositories_are_refused_with_advice(team, capsys, case, advice):
    plain = team / "plain"
    plain.mkdir()
    service_repo(team / "copy", "web-ts")
    repos = {
        "one": ["../orders-py"],
        "six": [f"../r{n}" for n in range(6)],
        "not-git": ["../orders-py", str(plain)],
        "same-name": ["../web-ts", "../copy/web-ts"],
    }[case]
    args = [arg for repo in repos for arg in ("--repo", repo)]
    assert main(["survey", *args]) == 2
    error = capsys.readouterr().err
    assert error.startswith("codetenet: ")
    assert advice in " ".join(error.split())
    assert not (team / "rules" / ".codetenet").exists()


def test_rule_set_lists_its_accepted_rules_and_drafts(team, capsys):
    rule_set = team / "rules" / "team"
    write_rule(rule_set / "rules", "arch/layers")
    write_rule(rule_set / "proposed", "naming/flags")
    (rule_set / "codetenet-ruleset.toml").write_text("", encoding="utf-8")
    args = ("--repo", "../orders-py", "--repo", "../web-ts", "--rule-set", "team")
    summary, text = survey(capsys, *args)
    assert summary["rule_set"]["accepted_rules"] == ["arch/layers"]
    assert summary["rule_set"]["drafts"] == ["naming/flags"]
    section = text.split("## Rule set `team`", 1)[1].split("## Repository", 1)[0]
    assert "1 accepted rule(s) in `team/rules/`:" in section
    assert "- `arch/layers`: Rule arch/layers (must, ai)" in section
    assert "1 draft(s) in `team/proposed/`, not active until accepted:" in section
    assert "- `naming/flags`: Rule naming/flags (must, ai)" in section

    _summary, text = survey(capsys, *args[:4], "--rule-set", "new-set")
    assert "The folder `new-set/` does not exist yet" in text


def test_a_repository_with_rules_out_of_sync_does_not_stop_the_survey(team, capsys):
    config = team / "web-ts" / ".codetenet" / "config.toml"
    config.parent.mkdir()
    config.write_text('[[sources]]\nname = "company"\ngit = "../x"\n', encoding="utf-8")
    write_rule(team / "web-ts" / ".codetenet" / "rules", "web/own-rule")
    summary, text = survey(capsys, "--repo", "../orders-py", "--repo", "../web-ts")
    web = summary["repositories"][1]
    assert "codetenet rules sync" in web["shared_rules_problem"]
    assert web["rules"] == 1
    assert "Its shared rules could not be loaded" in text
    assert "- `web/own-rule`: Rule web/own-rule (must, ai)" in text
