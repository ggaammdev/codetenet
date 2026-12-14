"""Smoke tests for change detection, on small temporary git repositories."""

import subprocess
from pathlib import Path

import pytest

from codetenet.change.diff import parse_diff
from codetenet.change.files import find_change, read_lines
from codetenet.errors import CodeTenetError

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


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *GIT_SETTINGS, *args],
        cwd=repo,
        capture_output=True,
        check=True,
    )


def write(repo: Path, path: str, lines: list[str]) -> None:
    full = repo / path
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes("".join(f"{line}\n" for line in lines).encode("utf-8"))


def numbered(name: str, count: int = 5) -> list[str]:
    return [f"{name} line {number}" for number in range(1, count + 1)]


def init_repo(repo: Path) -> None:
    repo.mkdir(exist_ok=True)
    git(repo, "init", "--quiet", "--initial-branch=main")
    git(repo, "config", "core.autocrlf", "false")


def commit_all(repo: Path, message: str) -> None:
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--no-verify", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A feature branch with every kind of change, on top of ``main``."""
    repo = tmp_path / "repo"
    init_repo(repo)
    for name in ("app.py", "gone.py", "moved.py", "renamed.py", "later.py"):
        write(repo, name, numbered(name))
    write(repo, "README.md", numbered("readme"))
    write(repo, "web/ui.ts", numbered("ui"))
    commit_all(repo, "base")

    git(repo, "checkout", "--quiet", "-b", "feature")
    write(
        repo, "app.py", [*numbered("app.py")[:1], "committed", *numbered("app.py")[2:]]
    )
    commit_all(repo, "committed change")

    # A commit on main after the branch point is not part of the change.
    git(repo, "checkout", "--quiet", "main")
    write(repo, "later.py", ["main only", *numbered("later.py")])
    commit_all(repo, "main moves on")
    git(repo, "checkout", "--quiet", "feature")

    lines = numbered("app.py")
    lines[1], lines[3] = "committed", "unstaged"
    write(repo, "app.py", lines)  # unstaged edit of line 4
    write(repo, "web/new.tsx", ["staged one", "staged two"])
    git(repo, "add", "web/new.tsx")  # staged new file
    write(repo, "README.md", [*numbered("readme"), "added"])
    write(repo, "Service.java", numbered("java", 3))  # untracked
    write(repo, "dir with space/ü.py", ["x = 1"])  # untracked, unusual name
    (repo / "gone.py").unlink()  # deleted
    git(repo, "mv", "moved.py", "moved_to.py")  # pure rename
    git(repo, "mv", "renamed.py", "renamed_to.py")  # rename with one edit
    lines = numbered("renamed.py")
    lines[2] = "edited"
    write(repo, "renamed_to.py", lines)
    (repo / "image.bin").write_bytes(b"\x89PNG\r\n\x00\x00binary")
    write(repo, "node_modules/lib/index.js", ["module.exports = 1"])
    write(repo, "app.min.js", ["minified"])
    write(repo, "package-lock.json", ["{}"])
    write(repo, ".codetenet/rules/x/y.md", ["rule"])
    return repo


def changed(repo: Path, **kwargs: object) -> dict[str, tuple[object, ...]]:
    change = find_change(repo, **kwargs)
    return {file.path: (file.language, file.changed_lines) for file in change.files}


def test_branch_change_finds_changed_lines(repo: Path) -> None:
    assert changed(repo) == {
        "app.py": ("python", ((2, 2), (4, 4))),
        "README.md": (None, ((6, 6),)),
        "Service.java": ("java", ((1, 3),)),
        "dir with space/ü.py": ("python", ((1, 1),)),
        "renamed_to.py": ("python", ((3, 3),)),
        "web/new.tsx": ("typescript", ((1, 2),)),
    }


def test_change_records_base_and_root(repo: Path) -> None:
    change = find_change(repo / "web")
    assert change.root == repo.resolve()
    assert change.base == "main"
    assert change.merge_base is not None
    app = next(file for file in change.files if file.path == "app.py")
    assert app.is_changed(2)
    assert not app.is_changed(3)


def test_config_sets_base_and_exclude(repo: Path) -> None:
    git(repo, "branch", "trunk", "feature")
    (repo / ".codetenet" / "config.toml").write_bytes(
        b'base_branch = "trunk"\nexclude = ["web/**"]\n'
    )
    files = changed(repo)
    assert "web/new.tsx" not in files
    # Against trunk the committed edit of line 2 is no longer part of the change.
    assert files["app.py"] == ("python", ((4, 4),))
    assert changed(repo, base="main")["app.py"] == ("python", ((2, 2), (4, 4)))


def test_paths_mode_checks_whole_files(repo: Path) -> None:
    (repo / ".gitignore").write_bytes(b"ignored.py\n")
    write(repo, "web/ignored.py", ["ignored"])
    write(repo, "web/node_modules/x.js", ["x"])
    files = changed(repo / "web", paths=[Path(), Path("../app.py")])
    assert files == {
        "app.py": ("python", ((1, 5),)),
        "web/new.tsx": ("typescript", ((1, 2),)),
        "web/ui.ts": ("typescript", ((1, 5),)),
    }


def test_user_errors_say_what_to_do(tmp_path: Path, repo: Path) -> None:
    with pytest.raises(CodeTenetError, match="not inside a git repository"):
        find_change(tmp_path)
    with pytest.raises(CodeTenetError, match="--base"):
        find_change(repo, base="no-such-branch")
    with pytest.raises(CodeTenetError, match="does not exist"):
        find_change(repo, paths=[Path("missing.py")])
    (repo / ".codetenet" / "config.toml").write_bytes(b"colour = 1\n")
    with pytest.raises(CodeTenetError, match="unknown setting"):
        find_change(repo)


def test_no_base_branch_is_an_error(tmp_path: Path) -> None:
    repo = tmp_path / "other"
    init_repo(repo)
    write(repo, "a.py", ["a"])
    commit_all(repo, "first")
    git(repo, "branch", "-m", "trunk")
    with pytest.raises(CodeTenetError, match="No base branch found"):
        find_change(repo)


def test_parse_diff_handles_quoting_and_deletions() -> None:
    diff = "\n".join(
        [
            'diff --git "a/tab\\there.py" "b/tab\\there.py"',
            '--- "a/tab\\there.py"',
            '+++ "b/tab\\there.py"',
            "@@ -1,0 +2,2 @@",
            "+++ not a header",
            "+@@ -9 +9 @@ not a hunk",
            "@@ -7 +9 @@",
            "-old",
            "+new",
            "@@ -20,3 +21,0 @@",
            "-removed only",
            "diff --git a/with space.py b/with space.py",
            "--- a/with space.py\t",
            "+++ b/with space.py\t",
            "@@ -1 +1 @@",
            "diff --git a/deleted.py b/deleted.py",
            "--- a/deleted.py",
            "+++ /dev/null",
            "@@ -1,2 +0,0 @@",
            "diff --git a/caf\\303\\251.py b/caf\\303\\251.py",
            '+++ "b/caf\\303\\251.py"',
            "@@ -0,0 +1 @@",
        ]
    )
    assert parse_diff(diff) == {
        "tab\there.py": ((2, 3), (9, 9)),
        "with space.py": ((1, 1),),
        "café.py": ((1, 1),),
    }


def test_read_lines_numbers_lines_like_git(tmp_path: Path) -> None:
    path = tmp_path / "crlf.py"
    path.write_bytes(b"\xef\xbb\xbfa\r\nb\x0cc\r\n\r\nlast")
    assert read_lines(path) == ["a", "b\x0cc", "", "last"]
