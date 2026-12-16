"""Paths, git and file helpers shared by the scripts that build demo repositories.

make_demo_repo.py builds the plain, layered and team demos with them, and
make_scale_rules.py its rules repository. Nothing here is run on its own.
"""

import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
BUILD = ROOT / "build"
SKIPPED_NAMES = {".DS_Store"}
GIT_SETTINGS = [
    "-c",
    "user.name=CodeTenet Demo",
    "-c",
    "user.email=demo@example.invalid",
    "-c",
    "core.autocrlf=false",
    "-c",
    "commit.gpgsign=false",
]


def git(repo: Path, *args: str) -> None:
    """Run one git command in ``repo`` and fail with its output if it fails."""
    result = subprocess.run(
        ["git", *GIT_SETTINGS, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{result.stderr}")


def files_under(root: Path) -> list[str]:
    """Return the files under ``root`` as sorted relative POSIX paths."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name not in SKIPPED_NAMES
    )


def copy_files(source: Path, target: Path, relative_paths: list[str]) -> None:
    """Copy files byte for byte, creating folders as needed."""
    for relative in relative_paths:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / relative, destination)


def _make_writable_and_retry(
    function: Callable[[str], object], path: str, _error: BaseException
) -> None:
    # git marks its object files read-only, which stops rmtree on Windows.
    Path(path).chmod(stat.S_IWRITE)
    function(path)


def prepare_out(out: Path) -> None:
    """Make ``out`` an empty folder. Only folders strictly inside build/ are deleted."""
    if out.exists():
        resolved, build_dir = out.resolve(), BUILD.resolve()
        if resolved == build_dir or not resolved.is_relative_to(build_dir):
            raise SystemExit(
                f"{out} already exists and is not a folder inside {BUILD}. "
                "Remove it yourself or choose another --out, such as build/demo-repo."
            )
        shutil.rmtree(out, onexc=_make_writable_and_retry)
    out.mkdir(parents=True)


def init_repo(out: Path) -> None:
    """Make ``out`` an empty git repository on the branch ``main``."""
    git(out, "init", "--quiet", "--initial-branch=main")
    git(out, "config", "core.autocrlf", "false")


def commit_all(out: Path, message: str) -> None:
    """Commit every file in ``out``, ignored ones too."""
    git(out, "add", "--all", "--force", ".")
    git(out, "commit", "--quiet", "--no-verify", "-m", message)
