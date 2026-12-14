"""Build the demo git repository from demo/base/ and demo/change/.

Usage: uv run python scripts/make_demo_repo.py [--out build/demo-repo]

The repository gets demo/base/ committed on `main`, then the branch
`feature/checkout` with demo/change/ laid over it. Half of the changed files
are committed on the branch and the other half are left uncommitted, so a
check sees committed changes, unstaged edits of tracked files and untracked
new files at the same time. The split is the same on every run.
"""

import argparse
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
BUILD = ROOT / "build"
DEFAULT_OUT = BUILD / "demo-repo"
BRANCH = "feature/checkout"
BASE_MESSAGE = "Shop back end: orders, web API, billing"
CHANGE_MESSAGE = "Add discount codes, checkout and refunds"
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


def split_change(base: Path, change: Path) -> tuple[list[str], list[str]]:
    """Split the change into files to commit and files to leave uncommitted.

    New and modified files are split separately, alternating in path order,
    so both halves contain new files and modified files.
    """
    changed = files_under(change)
    new = [path for path in changed if not (base / path).is_file()]
    modified = [path for path in changed if (base / path).is_file()]
    for path in modified:
        if (base / path).read_bytes() == (change / path).read_bytes():
            raise SystemExit(f"demo/change/{path} is identical to demo/base/{path}")
    committed = new[0::2] + modified[0::2]
    uncommitted = new[1::2] + modified[1::2]
    return sorted(committed), sorted(uncommitted)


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


def build(out: Path) -> tuple[list[str], list[str]]:
    """Build the demo repository in ``out``; return the committed and open files."""
    base, change = DEMO / "base", DEMO / "change"
    committed, uncommitted = split_change(base, change)
    prepare_out(out)
    git(out, "init", "--quiet", "--initial-branch=main")
    git(out, "config", "core.autocrlf", "false")
    copy_files(base, out, files_under(base))
    git(out, "add", "--all", "--force", ".")
    git(out, "commit", "--quiet", "--no-verify", "-m", BASE_MESSAGE)
    git(out, "checkout", "--quiet", "-b", BRANCH)
    copy_files(change, out, committed)
    git(out, "add", "--force", "--", *committed)
    git(out, "commit", "--quiet", "--no-verify", "-m", CHANGE_MESSAGE)
    copy_files(change, out, uncommitted)
    return committed, uncommitted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder to build")
    args = parser.parse_args()
    if shutil.which("git") is None:
        print("git is not installed or not on the PATH.", file=sys.stderr)
        return 2
    committed, uncommitted = build(args.out)
    print(f"Built {args.out} on branch {BRANCH}.")
    print(f"Committed on the branch ({len(committed)}):")
    for path in committed:
        print(f"  {path}")
    print(f"Left uncommitted ({len(uncommitted)}):")
    for path in uncommitted:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
