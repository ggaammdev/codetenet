"""Run git commands. The only module that uses subprocess.

Every command runs from the repository root with settings that keep git's
output stable whatever the user's configuration: no colour, no external diff
or text conversion, ``a/`` and ``b/`` prefixes, and paths printed unescaped.

``remote_tags`` and ``fetch_rule_set`` are the engine's only network use, for
``codetenet rules sync`` alone (Architecture rule 1). Like every command here
they run with terminal prompts off, so a missing credential fails at once, and
with git's ``ext`` transport off.
"""

import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path, PureWindowsPath

from codetenet.errors import CodeTenetError

BASE_FALLBACKS: tuple[str, ...] = ("origin/HEAD", "main", "master")
"""Base references tried, in order, after ``--base`` and ``base_branch``."""

_GIT_SETTINGS = ("-c", "core.quotePath=false", "-c", "color.ui=false")
_FETCH_SETTINGS = ("-c", "protocol.ext.allow=never")
_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
_SCP_RE = re.compile(r"[^/\\:]+:")
"""``user@host:path``: a colon before any slash."""


def _run(cwd: Path | None, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(
            ["git", *_GIT_SETTINGS, *args],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
        )
    except FileNotFoundError as error:
        raise CodeTenetError(
            "git was not found. Install git and make sure the git command is on "
            "the PATH."
        ) from error


def _output(cwd: Path, args: Sequence[str]) -> str:
    result = _run(cwd, args)
    if result.returncode != 0:
        raise CodeTenetError(
            f"git {' '.join(args)} failed: {result.stderr.strip()}. "
            "Check that the repository is in a working state, for example with "
            "git status."
        )
    return result.stdout


def repo_root(start: Path) -> Path:
    """Return the root of the git repository that holds ``start``."""
    result = _run(start, ["rev-parse", "--show-toplevel"])
    if result.returncode != 0 or not result.stdout.strip():
        raise CodeTenetError(
            f"{start} is not inside a git repository. Run codetenet inside the "
            "repository you want to check, or create one with git init."
        )
    return Path(result.stdout.strip()).resolve()


def top_level(folder: Path) -> tuple[Path | None, str]:
    """Return the root of the git repository that holds ``folder``.

    When there is none, returns ``None`` and git's message on one line, for
    an error that names the folder.
    """
    result = _run(folder, ["rev-parse", "--show-toplevel"])
    if result.returncode != 0 or not result.stdout.strip():
        said = " ".join(result.stderr.split()) or f"exit code {result.returncode}"
        return None, said
    return Path(result.stdout.strip()).resolve(), ""


def ref_exists(root: Path, ref: str) -> bool:
    """Return whether ``ref`` names a commit in the repository at ``root``."""
    if not ref or ref.startswith("-"):
        return False
    result = _run(root, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    return result.returncode == 0


def resolve_base(root: Path, explicit: str | None, configured: str | None) -> str:
    """Return the base reference: the first that exists of ``explicit`` (from
    ``--base``), ``configured`` (``base_branch``), ``origin/HEAD``, ``main`` and
    ``master``.

    An ``explicit`` base that doesn't exist is an error.
    """
    if explicit is not None:
        if not ref_exists(root, explicit):
            raise CodeTenetError(
                f"The base reference '{explicit}' was not found. Pass an existing "
                "branch, tag or commit with --base, or run git fetch first."
            )
        return explicit
    candidates = ((configured,) if configured else ()) + BASE_FALLBACKS
    for candidate in candidates:
        if ref_exists(root, candidate):
            return candidate
    raise CodeTenetError(
        f"No base branch found: tried {', '.join(candidates)}. Pass the branch "
        "your change will be merged into with --base, or set base_branch in "
        ".codetenet/config.toml."
    )


def merge_base(root: Path, base: str) -> str:
    """Return the commit where HEAD and ``base`` meet."""
    if not ref_exists(root, "HEAD"):
        raise CodeTenetError(
            "The repository has no commits yet. Make a first commit, or name the "
            "files to check with --paths."
        )
    result = _run(root, ["merge-base", "HEAD", base])
    if result.returncode != 0:
        raise CodeTenetError(
            f"HEAD and '{base}' have no commit in common. Pass the branch your "
            "change will be merged into with --base."
        )
    return result.stdout.strip()


def diff_from(root: Path, commit: str) -> str:
    """Return the diff, with no context lines, from ``commit`` to the working
    tree (staged and unstaged changes together).

    Renamed files are detected, so a renamed file shows only its edited lines.
    """
    return _output(
        root,
        [
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--no-relative",
            "--unified=0",
            "--find-renames",
            "--ignore-submodules=all",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            commit,
            "--",
        ],
    )


def untracked_files(root: Path) -> list[str]:
    """Return the untracked files that git doesn't ignore, relative to ``root``."""
    output = _output(root, ["ls-files", "-z", "--others", "--exclude-standard"])
    return [path for path in output.split("\0") if path]


def listed_files(root: Path, pathspecs: Sequence[str]) -> list[str]:
    """Return the tracked and untracked, not ignored, files under ``pathspecs``.

    ``pathspecs`` are literal paths relative to ``root``. With none, every such
    file in the repository is returned.
    """
    output = _output(
        root,
        [
            "--literal-pathspecs",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            *pathspecs,
        ],
    )
    return sorted({path for path in output.split("\0") if path})


def git_address(value: str, root: Path) -> str:
    """Return the address to give git for a source's ``git`` value.

    A URL (``scheme://``) or an scp-like address (``user@host:path``) stays as
    it is. Anything else is a folder path, absolute or relative to ``root``,
    and becomes a ``file://`` URL, so that git clones it like a remote one.
    """
    if _URL_RE.match(value):
        return value
    path = Path(value)
    if not path.is_absolute():
        if _SCP_RE.match(value) and not PureWindowsPath(value).drive:
            return value
        path = root / path
    return path.resolve().as_uri()


def remote_tags(git: str) -> list[str]:
    """Return the names of the tags of the repository at the address ``git``.

    Runs ``git ls-remote --tags --refs``. Raises ``CodeTenetError`` quoting
    git's error when it fails.
    """
    _refuse_option(git, "git address")
    args = ["ls-remote", "--tags", "--refs", "--", git]
    result = _run(None, [*_FETCH_SETTINGS, *args])
    if result.returncode != 0:
        raise _fetch_error(args, git, result)
    prefix = "refs/tags/"
    refs = (line.partition("\t")[2] for line in result.stdout.splitlines())
    return [ref.removeprefix(prefix) for ref in refs if ref.startswith(prefix)]


def fetch_rule_set(git: str, tag: str, dest: Path) -> str:
    """Clone the repository at the address ``git`` at the tag ``tag`` into the new
    folder ``dest``, one commit deep, and return the commit's hash.

    Raises ``CodeTenetError`` quoting git's error when it fails.
    """
    _refuse_option(git, "git address")
    _refuse_option(tag, "tag")
    clone = ["clone", "--quiet", "--depth", "1", "--branch", tag, "--", git]
    result = _run(dest.parent, [*_FETCH_SETTINGS, *clone, str(dest)])
    if result.returncode != 0:
        raise _fetch_error(clone, git, result)
    head = ["rev-parse", "HEAD"]
    result = _run(dest, head)
    if result.returncode != 0:
        raise _fetch_error(head, git, result)
    return result.stdout.strip()


def _refuse_option(value: str, what: str) -> None:
    """Refuse a value that git would read as an option."""
    if value.startswith("-"):
        raise CodeTenetError(
            f'The {what} "{value}" starts with "-", which git would read as an '
            f'option. Correct the {what} so that it doesn\'t start with "-".'
        )


def _fetch_error(
    args: Sequence[str], git: str, result: subprocess.CompletedProcess[str]
) -> CodeTenetError:
    said = " ".join(line.strip() for line in result.stderr.splitlines())
    said = " ".join(said.split()) or f"exit code {result.returncode}"
    return CodeTenetError(
        f"git {' '.join(args)} failed: {said.rstrip('.')}. Check that the address "
        "is right and that you have access to it: try "
        f"git ls-remote {git} by hand."
    )
