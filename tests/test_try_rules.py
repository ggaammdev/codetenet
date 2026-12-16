"""Smoke tests for `codetenet rules try`: regex rules counted on whole
repositories, created in the test's temporary folder."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_loader import AI_RULE, REGEX_RULE, write_rule

from codetenet.cli import main

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

PRINTS = "".join(f'print("step {n}")\n' for n in range(1, 7))
ALLOWED = "# codetenet: allow python/no-print the command line's own output\n"
GIT_SETTINGS = [
    "-c",
    "user.name=CodeTenet Test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
]


def git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", *GIT_SETTINGS, *args], cwd=folder, capture_output=True, check=True
    )


def repository(folder: Path, files: dict[str, str]) -> Path:
    """A git repository with ``files`` committed, plus one untracked file."""
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    git(folder, "init", "--quiet")
    git(folder, "add", "--all")
    git(folder, "commit", "--quiet", "--no-verify", "-m", "Add the files")
    (folder / "src" / "untracked.py").write_text('print("new")\n', encoding="utf-8")
    return folder


def tree(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder``, ``.git`` included, with its bytes."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two repositories, orders and web, and a folder of drafts; the current
    folder is the test's folder, outside any repository."""
    repository(
        tmp_path / "orders",
        {
            "src/app.py": f"{PRINTS}{ALLOWED}print('allowed')\n",
            "src/scripts/tool.py": 'print("excluded by the rule")\n',
            "docs/notes.py": 'print("outside the rule\'s paths")\n',
            "build/out.py": 'print("skipped like a check skips it")\n',
        },
    )
    repository(tmp_path / "web", {"src/main.ts": "console.log(1);\n"})
    write_rule(tmp_path / "drafts", "python/no-print", REGEX_RULE)
    write_rule(tmp_path / "drafts", "arch/db-via-repository", AI_RULE)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_try_counts_flagged_lines_and_changes_no_file(setup, capsys):
    before = {name: tree(setup / name) for name in ("orders", "web", "drafts")}
    args = ["rules", "try", "--rules-dir", "drafts", "--repo", "orders"]
    args += ["--repo", str(setup / "web")]
    assert main([*args, "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [(repo["name"], repo["files"]) for repo in result["repositories"]] == [
        ("orders", 4),
        ("web", 2),
    ]
    ai_rule, regex_rule = result["rules"]
    assert (ai_rule["id"], ai_rule["counted"], ai_rule["repositories"]) == (
        "arch/db-via-repository",
        False,
        [],
    )
    orders, web = regex_rule["repositories"]
    assert orders == {
        "name": "orders",
        "files_in_scope": 2,
        "flagged": 7,
        "places": [*(f"src/app.py:{n}" for n in range(1, 7)), "src/untracked.py:1"],
        "allowed": 1,
        "allowed_places": ["src/app.py:8"],
    }
    assert (web["places"], web["files_in_scope"]) == (["src/untracked.py:1"], 1)

    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        "Tried 2 rule(s) from drafts: 1 regex rule(s) counted, 1 AI rule(s) not "
        "counted."
    )
    start = lines.index("arch/db-via-repository: AI rule: not counted")
    assert lines[start + 1 : start + 11] == [
        "python/no-print:",
        "  orders: 7 flagged line(s) in 2 file(s) in the rule's scope; 1 more "
        "line(s) allowed by codetenet: allow comments",
        *(f"    src/app.py:{n}" for n in range(1, 6)),
        "    and 2 more; --json lists every place",
        "  web: 1 flagged line(s) in 1 file(s) in the rule's scope",
        "    src/untracked.py:1",
    ]
    assert {name: tree(setup / name) for name in before} == before


def test_try_without_repo_uses_the_current_repository(setup, capsys, monkeypatch):
    monkeypatch.chdir(setup / "orders" / "src")
    assert main(["rules", "try", "--rules-dir", "../../drafts", "--json"]) == 0
    [repository] = json.loads(capsys.readouterr().out)["repositories"]
    assert (repository["name"], repository["files"]) == ("orders", 4)
    assert not (setup / "orders" / ".codetenet").exists()


def test_a_broken_config_leaves_out_its_excludes_and_says_so(setup, capsys):
    config = setup / "web" / ".codetenet" / "config.toml"
    config.parent.mkdir()
    config.write_text('exclude = ["src/**"]\ncolour = "blue"\n', encoding="utf-8")
    args = ["rules", "try", "--rules-dir", "drafts", "--repo", "web"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "Warning: web: its .codetenet/config.toml could not be read" in out
    assert "colour" in out
    assert "  web: 1 flagged line(s) in 1 file(s) in the rule's scope" in out


def test_a_draft_that_does_not_load_is_named_and_the_others_are_tried(setup, capsys):
    broken = setup / "drafts" / "old" / "broken.md"
    broken.parent.mkdir()
    broken.write_text(
        "---\nid: old/broken\ntitle: No why\nseverity: must\n---\n\nA rule.\n",
        encoding="utf-8",
    )
    args = ["rules", "try", "--rules-dir", "drafts", "--repo", "orders"]
    assert main([*args, "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    [problem] = result["broken"]
    assert problem["path"].endswith("old/broken.md")
    assert "## Why" in problem["problem"]
    assert [rule["id"] for rule in result["rules"]] == [
        "arch/db-via-repository",
        "python/no-print",
    ]
    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("1 rule file(s) don't load and were not tried.")
    assert lines[1].startswith("Warning: ")
    assert "old/broken.md doesn't load, so it was not tried: " in lines[1]
    assert (
        "  orders: 7 flagged line(s) in 2 file(s) in the rule's scope; 1 more "
        "line(s) allowed by codetenet: allow comments" in lines
    )

    for name in ("python/no-print", "arch/db-via-repository"):
        (setup / "drafts" / f"{name}.md").unlink()
    assert main(args) == 2
    error = capsys.readouterr().err
    assert "nothing to try" in error
    assert "old/broken.md" in error


def test_one_folder_named_twice_in_another_case_is_named_twice(setup, capsys):
    if not (setup / "ORDERS").exists():
        pytest.skip("the file system tells case apart")
    args = ["rules", "try", "--rules-dir", "drafts", "--repo", "orders"]
    assert main([*args, "--repo", "ORDERS"]) == 2
    assert "is named twice" in capsys.readouterr().err
