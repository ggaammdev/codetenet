"""Smoke tests for loading the layers: shared rule sets and the repository's own
rules, in `check`, `prepare`, `rules list` and `rules lint`. No network: the
rules repository is a git repository in the test's temporary folder, or the
copies and the lock are written directly."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from codetenet.cli import main
from codetenet.rules.sources import LockEntry, copy_hash, write_lock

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
title: Rule {rule_id}
severity: must
pattern: 'forbidden\\('
---

Call allowed, never forbidden.

## Why

A reason.

## Don't

```python
forbidden(x)
```

## Do

```python
allowed(x)
```
"""

COMPANY = ["arch/layers", "money/cents"]
PLATFORM = ["java/no-system-out"]
OWN = ["naming/flags"]
SYNC_ADVICE = "codetenet rules sync"
COMMANDS = (
    ["check", "--base", "HEAD"],
    ["prepare", "--base", "HEAD"],
    ["rules", "list"],
    ["rules", "lint"],
)


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *GIT_SETTINGS, *args], cwd=repo, capture_output=True, check=True
    )


def write_rule(rules_dir: Path, rule_id: str) -> Path:
    path = rules_dir / f"{rule_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(RULE.format(rule_id=rule_id).encode("utf-8"))
    return path


def write_rule_set(folder: Path, rule_ids: list[str], manifest: str = "") -> None:
    folder.mkdir(parents=True)
    (folder / "codetenet-ruleset.toml").write_bytes(manifest.encode("utf-8"))
    for rule_id in rule_ids:
        write_rule(folder / "rules", rule_id)


def source(name: str, paths: str = "") -> str:
    text = f'[[sources]]\nname = "{name}"\ngit = "../rules"\nfolder = "{name}"\n'
    return text + (f"paths = {paths}\n" if paths else "")


def write_config(repo: Path, text: str) -> None:
    (repo / ".codetenet").mkdir(exist_ok=True)
    (repo / ".codetenet" / "config.toml").write_bytes(text.encode("utf-8"))


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A code repository with one commit, two synced sources (written directly,
    as `rules sync` writes them) and one rule of its own."""
    repo = tmp_path / "code"
    repo.mkdir()
    git(repo, "init", "--quiet")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Start")
    write_config(repo, source("company") + source("platform", '["web/**"]'))
    shared = repo / ".codetenet" / "shared"
    write_rule_set(shared / "company", COMPANY, 'locked = ["money/*"]\n')
    write_rule_set(shared / "platform", PLATFORM)
    write_rule(repo / ".codetenet" / "rules", OWN[0])
    lock_copies(repo)
    monkeypatch.chdir(repo)
    return repo


def lock_copies(repo: Path) -> None:
    """Write the lock for the copies as they are now."""
    entries = []
    for name in ("company", "platform"):
        copied = copy_hash(repo / ".codetenet" / "shared" / name)
        entries.append(
            LockEntry(
                name, "../rules", name, "v1.0.0", "0" * 40, copied.files, copied.hash
            )
        )
    write_lock(repo, entries)


def test_rules_list_shows_every_layer_sorted_by_id_after_a_sync(
    tmp_path, monkeypatch, capsys
):
    rules = tmp_path / "rules"
    write_rule_set(rules / "company", COMPANY, 'locked = ["money/*"]\n')
    write_rule_set(rules / "platform", PLATFORM)
    git(rules, "init", "--quiet")
    git(rules, "add", "--all")
    git(rules, "commit", "--quiet", "--no-verify", "-m", "Rules")
    git(rules, "tag", "v1.0.0")
    repo = tmp_path / "code"
    repo.mkdir()
    git(repo, "init", "--quiet")
    write_config(repo, source("company") + source("platform"))
    write_rule(repo / ".codetenet" / "rules", OWN[0])
    monkeypatch.chdir(repo)
    assert run(capsys, "rules", "sync")[0] == 0

    code, out, err = run(capsys, "rules", "list")
    assert (code, err) == (0, "")
    lines = out.splitlines()
    assert lines[0].split() == ["ID", "TITLE", "SEVERITY", "KIND", "SOURCE", "SCOPE"]
    rows = [line.split("  ")[0] for line in lines[1:]]
    assert rows == ["arch/layers", "java/no-system-out", "money/cents", "naming/flags"]
    assert "regex  company           everywhere" in lines[1]
    assert "regex  company (locked)  everywhere" in lines[3]
    assert "regex  repository        everywhere" in lines[4]

    data = json.loads(run(capsys, "rules", "list", "--json")[1])
    assert [(r["id"], r["source"], r["locked"]) for r in data] == [
        ("arch/layers", "company", False),
        ("java/no-system-out", "platform", False),
        ("money/cents", "company", True),
        ("naming/flags", "repository", False),
    ]
    assert run(capsys, "rules", "lint") == (
        0,
        "4 rules in 3 layer(s), no problems.\n",
        "",
    )


def _edited_copy(repo: Path) -> None:
    rule = repo / ".codetenet" / "shared" / "company" / "rules" / "arch" / "layers.md"
    rule.write_bytes(rule.read_bytes().replace(b"A reason.", b"Another reason."))


def _deleted_file(repo: Path) -> None:
    (
        repo / ".codetenet" / "shared" / "company" / "rules" / "money" / "cents.md"
    ).unlink()


def _extra_file(repo: Path) -> None:
    write_rule(repo / ".codetenet" / "shared" / "platform" / "rules", "java/extra")


def _lock_entry_without_source(repo: Path) -> None:
    write_config(repo, source("company"))
    shutil.rmtree(repo / ".codetenet" / "shared" / "platform")


def _source_without_lock_entry(repo: Path) -> None:
    write_config(
        repo, source("company") + source("platform", '["web/**"]') + source("web")
    )


@pytest.mark.parametrize(
    ("break_it", "expected"),
    [
        (_edited_copy, ".codetenet/shared/company/: the copy doesn't match"),
        (_deleted_file, ".codetenet/shared/company/: the copy doesn't match"),
        (_extra_file, ".codetenet/shared/platform/: the copy doesn't match"),
        (_lock_entry_without_source, 'the entry "platform" belongs to no source'),
        (_source_without_lock_entry, 'there is no entry for the source "web"'),
    ],
)
def test_copies_that_dont_match_the_lock_stop_every_command(
    repo, capsys, break_it, expected
):
    break_it(repo)
    for command in COMMANDS:
        code, out, err = run(capsys, *command)
        assert code == 2, (command, out, err)
        assert expected in out + err and SYNC_ADVICE in out + err, (command, err)
    assert not (repo / ".codetenet" / ".runs").exists()


def test_an_own_rule_with_a_shared_id_names_both_files(repo, capsys):
    write_rule(repo / ".codetenet" / "rules", "arch/layers")
    for command in COMMANDS:
        code, out, err = run(capsys, *command)
        assert code == 2, command
        assert (
            ".codetenet/rules/arch/layers.md: the id 'arch/layers' is also used by "
            "the shared rule .codetenet/shared/company/rules/arch/layers.md."
        ) in out + err


def test_a_source_with_paths_applies_its_rules_only_there(repo, capsys):
    for path in ("web/app.py", "src/main.py"):
        (repo / path).parent.mkdir()
        (repo / path).write_bytes(b"forbidden(1)\n")
    code, out, _err = run(capsys, "check", "--base", "HEAD", "--explain", "--json")
    assert code == 0
    files = {item["path"]: item["rules"] for item in json.loads(out)["files"]}
    assert files == {
        "src/main.py": ["arch/layers", "money/cents", "naming/flags"],
        "web/app.py": [
            "arch/layers",
            "java/no-system-out",
            "money/cents",
            "naming/flags",
        ],
    }
    code, out, _err = run(capsys, "check", "--base", "HEAD", "--json")
    assert code == 1
    found = {(f["file"], f["rule_id"]) for f in json.loads(out)["findings"]}
    assert ("web/app.py", "java/no-system-out") in found
    assert ("src/main.py", "java/no-system-out") not in found
    assert len(found) == 7


def test_a_rule_set_that_needs_a_newer_codetenet_stops_every_command(repo, capsys):
    manifest = repo / ".codetenet" / "shared" / "platform" / "codetenet-ruleset.toml"
    manifest.write_bytes(b'requires_codetenet = "99.0.0"\n')
    lock_copies(repo)
    for command in (*COMMANDS, ["survey"]):
        code, out, err = run(capsys, *command)
        assert code == 2, command
        assert (
            ".codetenet/shared/platform/codetenet-ruleset.toml: this rule set needs "
            "CodeTenet 99.0.0 or later"
        ) in out + err
        assert "Run uv tool upgrade codetenet, then try again." in out + err


def test_survey_lists_the_shared_rules_with_their_source(repo, capsys):
    (repo / "app.py").write_bytes(b"".join(b"allowed(%d)\n" % n for n in range(12)))
    code, out, err = run(capsys, "survey", "--json")
    assert (code, err) == (0, "")
    summary = json.loads(out)
    assert summary["rules"] == 4
    text = Path(summary["survey_file"]).read_text(encoding="utf-8")
    assert "1 rule(s) in `.codetenet/rules/`:\n\n- `naming/flags`" in text
    assert (
        "3 shared rule(s) in `.codetenet/shared/`, from the rule sets that "
        "`.codetenet/config.toml` names. A rule of this repository can't have the "
        "ID of one of them:\n\n"
        "- `arch/layers`: Rule arch/layers (must, regex; source `company`)\n"
        "- `money/cents`: Rule money/cents (must, regex; source `company`)\n"
        "- `java/no-system-out`: Rule java/no-system-out (must, regex; source "
        "`platform`)\n"
    ) in text


def test_accept_refuses_a_draft_with_a_shared_id_and_names_the_source(repo, capsys):
    proposed = repo / ".codetenet" / "proposed"
    clash = write_rule(proposed, "money/cents")
    fine = write_rule(proposed, "naming/units")
    code, out, err = run(capsys, "rules", "accept", "--all")
    assert (code, out) == (2, "")
    assert (
        ".codetenet/proposed/money/cents.md: the shared rule "
        '.codetenet/shared/company/rules/money/cents.md of the source "company" '
        "has the id 'money/cents'."
    ) in err
    assert clash.is_file() and fine.is_file()
    assert not (repo / ".codetenet" / "rules" / "naming" / "units.md").exists()

    assert run(capsys, "rules", "accept", "naming/units")[0] == 0
    assert (repo / ".codetenet" / "rules" / "naming" / "units.md").is_file()
    assert not (
        repo / ".codetenet" / "shared" / "company" / "rules" / "naming"
    ).exists()
    assert run(capsys, "rules", "lint")[0] == 0
