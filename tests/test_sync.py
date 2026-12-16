"""Smoke tests for `codetenet rules sync`, with rules repositories in the test's
temporary folder and no network."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_loader import AI_RULE, REGEX_RULE, write_rule

import codetenet.change.git as git_module
from codetenet.change.config import load_config
from codetenet.change.git import git_address
from codetenet.cli import main
from codetenet.rules.ruleset import newest_tag
from codetenet.rules.sources import CopyHash, compare_sources, copy_hash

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
NEW_IN_1_1 = "Added in v1.1.0."
COMPANY = '[[sources]]\nname = "company"\ngit = "../rules"\nfolder = "company"\n'
PLATFORM = '[[sources]]\nname = "platform"\ngit = "../rules"\nfolder = "platform"\n'


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *GIT_SETTINGS, *args],
        cwd=repo,
        capture_output=True,
        check=True,
        text=True,
    )
    return result.stdout.strip()


@pytest.fixture(scope="module")
def rules_template(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """A rules repository with the rule sets company/ and platform/.

    Tags: ``v1.0.0`` and ``1.1.0`` on the first commit, ``v1.1.0`` (which adds
    a sentence to a rule) and ``nightly`` on the second. Returns the folder
    and the commit of ``v1.1.0``.
    """
    repo = tmp_path_factory.mktemp("template") / "rules"
    (repo / "company").mkdir(parents=True)
    (repo / "company" / "codetenet-ruleset.toml").write_bytes(b'locked = ["arch/*"]\n')
    write_rule(repo / "company" / "rules", "arch/db-via-repository", AI_RULE)
    write_rule(repo / "company" / "rules", "python/no-print", REGEX_RULE)
    (repo / "platform").mkdir()
    (repo / "platform" / "codetenet-ruleset.toml").write_bytes(b"")
    java_rule = REGEX_RULE.replace("python/no-print", "java/no-system-out")
    write_rule(repo / "platform" / "rules", "java/no-system-out", java_rule)
    git(repo, "init", "--quiet", "--initial-branch=main")
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--no-verify", "-m", "First rules")
    for tag in ("v1.0.0", "1.1.0"):
        git(repo, "tag", tag)
    rule = repo / "company" / "rules" / "python" / "no-print.md"
    rule.write_bytes(rule.read_bytes() + f"\n{NEW_IN_1_1}\n".encode())
    git(repo, "commit", "--quiet", "--no-verify", "-am", "Explain more")
    for tag in ("v1.1.0", "nightly"):
        git(repo, "tag", tag)
    return repo, git(repo, "rev-parse", "HEAD")


@pytest.fixture
def code(tmp_path: Path, rules_template: tuple[Path, str], monkeypatch) -> Path:
    """A code repository whose config names the source company, next to a copy
    of the rules repository."""
    shutil.copytree(rules_template[0], tmp_path / "rules")
    repo = tmp_path / "code"
    repo.mkdir()
    git(repo, "init", "--quiet")
    write_config(repo, COMPANY)
    monkeypatch.chdir(repo)
    return repo


def write_config(repo: Path, text: str) -> None:
    (repo / ".codetenet").mkdir(exist_ok=True)
    (repo / ".codetenet" / "config.toml").write_bytes(text.encode("utf-8"))


def sync(capsys, *args: str) -> tuple[int, str, str]:
    code = main(["rules", "sync", *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def tree(folder: Path) -> dict[str, bytes | None]:
    """Every path under ``folder`` with its content (``None`` for a folder)."""
    return {
        path.relative_to(folder).as_posix(): None
        if path.is_dir()
        else path.read_bytes()
        for path in folder.rglob("*")
    }


def lock(repo: Path) -> dict:
    return json.loads((repo / ".codetenet" / "rules.lock").read_text(encoding="utf-8"))


def copied_rule(repo: Path) -> str:
    path = (
        repo / ".codetenet" / "shared" / "company" / "rules" / "python" / "no-print.md"
    )
    return path.read_text(encoding="utf-8")


def test_first_sync_takes_the_newest_tag_and_a_second_runs_no_git(
    code, rules_template, monkeypatch, capsys
):
    assert sync(capsys) == (0, "company: v1.1.0, 2 rules (1 locked)\n", "")
    text = (code / ".codetenet" / "rules.lock").read_text(encoding="utf-8")
    assert text == json.dumps(lock(code), indent=2) + "\n"
    copied = copy_hash(code / ".codetenet" / "shared" / "company")
    assert lock(code) == {
        "version": 1,
        "sources": [
            {
                "name": "company",
                "git": "../rules",
                "folder": "company",
                "tag": "v1.1.0",
                "commit": rules_template[1],
                "files": 3,
                "hash": copied.hash,
            }
        ],
    }
    assert copied.files == 3
    assert NEW_IN_1_1 in copied_rule(code)
    assert not (code / ".codetenet" / ".runs").exists()

    before = tree(code / ".codetenet")
    (code.parent / "rules").rename(code.parent / "rules-away")

    def no_git(*args: object) -> None:
        raise AssertionError(f"git was run: {args}")

    monkeypatch.setattr(git_module, "_run", no_git)
    assert sync(capsys) == (0, "company: v1.1.0, unchanged\n", "")
    assert tree(code / ".codetenet") == before


def test_update_and_pin_move_the_tag_and_an_edited_copy_is_restored(code, capsys):
    assert sync(capsys, "--pin", "company=v1.0.0")[:2] == (
        0,
        "company: v1.0.0, 2 rules (1 locked)\n",
    )
    assert NEW_IN_1_1 not in copied_rule(code)
    assert sync(capsys)[:2] == (0, "company: v1.0.0, unchanged\n")
    assert sync(capsys, "--update")[:2] == (
        0,
        "company: v1.0.0 to v1.1.0, 2 rules (1 locked)\n",
    )
    assert lock(code)["sources"][0]["tag"] == "v1.1.0"
    assert NEW_IN_1_1 in copied_rule(code)
    assert sync(capsys, "--pin", "company=v1.0.0")[:2] == (
        0,
        "company: v1.1.0 to v1.0.0, 2 rules (1 locked)\n",
    )
    assert NEW_IN_1_1 not in copied_rule(code)

    pinned, original = lock(code), copied_rule(code)
    rule = (
        code / ".codetenet" / "shared" / "company" / "rules" / "python" / "no-print.md"
    )
    rule.write_text(original.replace("Prints", "Edited prints"), encoding="utf-8")
    sources = load_config(code, code).sources
    problems = compare_sources(code, sources).problems()
    assert [problem.file for problem in problems] == [".codetenet/shared/company/"]
    assert "run codetenet rules sync to restore it" in problems[0].reason
    assert sync(capsys)[:2] == (
        0,
        "company: v1.0.0, copy restored, 2 rules (1 locked)\n",
    )
    assert (copied_rule(code), lock(code)) == (original, pinned)
    assert compare_sources(code, sources).agrees


def test_a_removed_source_loses_its_folder_and_lock_entry(code, capsys):
    write_config(code, f"{COMPANY}\n{PLATFORM}")
    assert sync(capsys)[:2] == (
        0,
        "company: v1.1.0, 2 rules (1 locked)\nplatform: v1.1.0, 1 rule\n",
    )
    write_config(code, COMPANY)
    exit_code, out, _err = sync(capsys, "--json")
    assert exit_code == 0
    data = json.loads(out)
    assert [(s["name"], s["changed"]) for s in data["sources"]] == [("company", False)]
    assert data["removed"] == ["platform"]
    assert [s["name"] for s in lock(code)["sources"]] == ["company"]
    assert sorted(path.name for path in (code / ".codetenet" / "shared").iterdir()) == [
        "company"
    ]
    write_config(code, "")
    assert sync(capsys)[:2] == (
        0,
        "company: removed\nNo [[sources]] in .codetenet/config.toml, so there are "
        "no rule sets to sync.\n",
    )
    assert sorted(path.name for path in (code / ".codetenet").iterdir()) == [
        "config.toml"
    ]


def _broken_rule_file(code: Path) -> None:
    rules = code.parent / "rules"
    rule = rules / "company" / "rules" / "python" / "no-print.md"
    rule.write_bytes(REGEX_RULE.split("## Do\n")[0].encode("utf-8"))
    git(rules, "commit", "--quiet", "--no-verify", "-am", "Break a rule")
    git(rules, "tag", "v2.0.0")


def _own_rule_with_a_shared_id(code: Path) -> None:
    write_rule(code / ".codetenet" / "rules", "python/no-print", REGEX_RULE)


def _exception_for_a_locked_rule(code: Path) -> None:
    write_config(
        code,
        COMPANY + '\n[[exceptions]]\nrule = "arch/db-via-repository"\n'
        'action = "off"\nreason = "Old code."\n',
    )


def _no_version_tag(code: Path) -> None:
    untagged = code.parent / "untagged"
    untagged.mkdir()
    git(untagged, "init", "--quiet")
    git(untagged, "commit", "--quiet", "--allow-empty", "-m", "Start")
    git(untagged, "tag", "nightly")
    write_config(code, COMPANY + '\n[[sources]]\nname = "x"\ngit = "../untagged"\n')


def _unreachable(code: Path) -> None:
    write_config(code, COMPANY + '\n[[sources]]\nname = "x"\ngit = "../missing"\n')


@pytest.mark.parametrize(
    ("break_it", "expected"),
    [
        (
            _broken_rule_file,
            "company/rules/python/no-print.md (company v2.0.0): the section "
            "'## Do' is missing. Add it.",
        ),
        (
            _own_rule_with_a_shared_id,
            ".codetenet/rules/python/no-print.md: the id 'python/no-print' is also "
            "used by the shared rule company/rules/python/no-print.md (company "
            "v1.1.0). A repository's own rule can't have the ID of a shared rule: "
            "rename or remove",
        ),
        (
            _exception_for_a_locked_rule,
            '[[exceptions]] entry 1: rule "arch/db-via-repository" is locked by the '
            'source "company", so no exception can switch it off or lower it. '
            "Remove the exception",
        ),
        (
            _no_version_tag,
            "x: the rules repository ../untagged has no version tag such as v1.0.0 "
            "(tags of other forms are ignored). Tag a release there",
        ),
        (_unreachable, "Check that the address is right and that you have access"),
    ],
)
def test_a_failed_sync_changes_nothing(code, capsys, break_it, expected):
    assert sync(capsys, "--pin", "company=v1.0.0")[0] == 0
    runs = code / ".codetenet" / ".runs"
    runs.mkdir()
    (runs / ".gitignore").write_bytes(b"*\n")
    break_it(code)
    before = tree(code / ".codetenet")
    exit_code, out, err = sync(capsys, "--update")
    assert (exit_code, out) == (2, "")
    assert "rules sync found" in err and "so it changed nothing" in err
    assert expected in err
    if break_it is _unreachable:
        assert "git ls-remote file:///" in err and "by hand." in err
    assert tree(code / ".codetenet") == before


def test_copy_hash_is_the_same_with_lf_and_crlf(tmp_path):
    for name, newline in (("lf", b"\n"), ("crlf", b"\r\n")):
        rules = tmp_path / name / "rules" / "a"
        rules.mkdir(parents=True)
        (tmp_path / name / "codetenet-ruleset.toml").write_bytes(
            b"locked = []" + newline
        )
        (rules / "b.md").write_bytes(b"one" + newline + b"two" + newline)
    expected = hashlib.sha256(
        b"codetenet-ruleset.toml\0locked = []\n\0rules/a/b.md\0one\ntwo\n\0"
    ).hexdigest()
    assert copy_hash(tmp_path / "lf") == CopyHash(2, f"sha256:{expected}")
    assert copy_hash(tmp_path / "crlf") == copy_hash(tmp_path / "lf")


def test_newest_tag_takes_the_highest_numbers_then_v():
    tags = ["v1.2.0", "1.10.0", "v1.9.9", "nightly", "v2", "release-3.0.0"]
    assert newest_tag(tags) == "1.10.0"
    assert newest_tag(["1.2.3", "v1.2.3", "1.2.2"]) == "v1.2.3"
    assert newest_tag(["vv1.2.3", "v1.2.3-rc1", "V1.2.3", "v1.2"]) is None


def test_git_address_turns_folder_paths_into_file_urls(tmp_path):
    for address in ("https://git.example.com/a.git", "git@git.example.com:a/r.git"):
        assert git_address(address, tmp_path) == address
    url = (tmp_path / "rules").resolve().as_uri()
    assert git_address("../rules", tmp_path / "code") == url
    assert git_address(str(tmp_path / "rules"), tmp_path / "code") == url
    assert url.startswith("file:///")


def test_bad_options_are_errors(code, capsys):
    for args, message in (
        (["--pin", "company"], "must be written as NAME=TAG"),
        (["--pin", "company=latest"], '"latest" is not a version tag'),
        (["--update", "billing"], '--update names "billing", which is not a source'),
        (
            ["--pin", "company=v9.9.9"],
            "Pin one of its version tags: v1.0.0, 1.1.0, v1.1.0.",
        ),
    ):
        exit_code, _out, err = sync(capsys, *args)
        assert exit_code == 2 and message in err, (args, err)


def test_only_sync_names_the_fetching_functions():
    """Architecture rule 1: only change/git.py and rules/sync.py name the two
    functions that fetch from a rules repository."""
    pattern = re.compile(r"\b(remote_tags|fetch_rule_set)\b")
    naming = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if pattern.search(path.read_text(encoding="utf-8"))
    }
    assert naming == {"change/git.py", "rules/sync.py"}


def test_a_lock_tag_that_is_not_a_version_tag_is_refused(code, capsys):
    assert sync(capsys)[0] == 0
    data = lock(code)
    data["sources"][0]["tag"] = "main"
    (code / ".codetenet" / "rules.lock").write_text(json.dumps(data), encoding="utf-8")
    status, _out, err = sync(capsys)
    assert status == 2
    assert 'the tag "main", which is not a version tag' in err
