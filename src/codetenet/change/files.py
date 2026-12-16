"""Find the changed files: languages, skip rules, settings and ``--paths`` mode.

The change is the difference between ``git merge-base HEAD <base>`` and the
working tree, plus untracked files that git doesn't ignore. With ``--paths``
the named files and folders are checked in full. Binary files, files over
1 MiB, deleted files, anything under ``.codetenet/``, the default excludes and
the ``exclude`` setting in ``.codetenet/config.toml`` (read by
``change/config.py``) are always skipped.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path

import pathspec

from codetenet.change import git
from codetenet.change.config import load_config
from codetenet.change.diff import Ranges, parse_diff, whole_file
from codetenet.errors import CodeTenetError
from codetenet.model import LANGUAGE_EXTENSIONS, Change, ChangedFile

MAX_FILE_BYTES = 1024 * 1024
"""Files larger than this are skipped."""

BINARY_SNIFF_BYTES = 8000
"""A file with a NUL byte in its first bytes is binary, as git decides."""

LOCK_FILES: tuple[str, ...] = (
    "*.lock",
    "*.lockfile",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "pnpm-lock.yaml",
    "bun.lockb",
)

DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".codetenet/",
    "node_modules/",
    "dist/",
    "build/",
    "target/",
    "bin/",
    "obj/",
    ".venv/",
    "*.min.js",
    *LOCK_FILES,
)
"""Always skipped, in ``.gitignore`` syntax relative to the repository root."""

_EXTENSION_LANGUAGES = {
    extension: language
    for language, extensions in LANGUAGE_EXTENSIONS.items()
    for extension in extensions
}


def language_for(path: str) -> str | None:
    """Return the language ID of ``path`` by its extension, or ``None``."""
    suffix = Path(path).suffix.lower()
    return _EXTENSION_LANGUAGES.get(suffix)


def exclude_spec(patterns: Iterable[str] = ()) -> pathspec.PathSpec:
    """Return the default excludes plus ``patterns`` as one ``.gitignore`` spec."""
    return pathspec.GitIgnoreSpec.from_lines([*DEFAULT_EXCLUDES, *patterns])


def skip_reason(root: Path, path: str, excludes: pathspec.PathSpec) -> str | None:
    """Return why ``path`` (relative to ``root``) is skipped, or ``None``."""
    if excludes.match_file(path):
        return "excluded"
    full = root / path
    if full.is_symlink() or not full.is_file():
        return "not a file"
    if full.stat().st_size > MAX_FILE_BYTES:
        return "over 1 MiB"
    with full.open("rb") as stream:
        if b"\0" in stream.read(BINARY_SNIFF_BYTES):
            return "binary"
    return None


def read_lines(path: Path) -> list[str]:
    """Return a text file's lines, numbered as git numbers them.

    The file is read as UTF-8 (invalid bytes are replaced). Lines are split at
    ``\\n`` only, and a ``\\r`` before it is removed.
    """
    text = path.read_bytes().decode("utf-8", errors="replace")
    lines = text.removeprefix("﻿").split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def find_change(
    start: Path, base: str | None = None, paths: Sequence[Path] | None = None
) -> Change:
    """Return the developer's change in the repository that holds ``start``.

    ``base`` is ``--base``. With ``paths`` (``--paths``, relative to ``start``)
    the named files and folders are checked in full instead.
    """
    root = git.repo_root(start)
    config = load_config(start, root)
    if paths:
        base_ref = commit = None
        candidates: dict[str, Ranges | None] = dict.fromkeys(
            _named_files(root, start, paths)
        )
    else:
        base_ref = git.resolve_base(root, base, config.base_branch)
        commit = git.merge_base(root, base_ref)
        candidates = dict(parse_diff(git.diff_from(root, commit)))
        candidates.update(dict.fromkeys(git.untracked_files(root)))
    files = _kept_files(root, candidates, exclude_spec(config.exclude))
    return Change(root=root, base=base_ref, merge_base=commit, files=tuple(files))


def repository_files(root: Path, exclude: Sequence[str] = ()) -> list[ChangedFile]:
    """Return the files of the repository at ``root`` that a check with
    ``--paths <root>`` covers, each with every line counted as changed.

    ``exclude`` is the repository's ``exclude`` setting; the usual skips
    apply too.
    """
    candidates: dict[str, Ranges | None] = dict.fromkeys(git.listed_files(root, []))
    return _kept_files(root, candidates, exclude_spec(exclude))


def _kept_files(
    root: Path, candidates: dict[str, Ranges | None], excludes: pathspec.PathSpec
) -> list[ChangedFile]:
    """Return the candidates that are not skipped and have a changed line, sorted."""
    return [
        changed
        for path in sorted(candidates)
        if skip_reason(root, path, excludes) is None
        and (changed := _changed_file(root, path, candidates[path])).changed_lines
    ]


def _changed_file(root: Path, path: str, ranges: Ranges | None) -> ChangedFile:
    if ranges is None:
        ranges = whole_file(len(read_lines(root / path)))
    return ChangedFile(path=path, language=language_for(path), changed_lines=ranges)


def _named_files(root: Path, start: Path, paths: Sequence[Path]) -> list[str]:
    files: set[str] = set()
    folders: list[str] = []
    for given in paths:
        full = (start / given).resolve()
        if not full.exists():
            raise CodeTenetError(
                f"--paths: {given} does not exist. Name existing files or folders."
            )
        if not full.is_relative_to(root):
            raise CodeTenetError(
                f"--paths: {given} is outside the repository {root}. "
                "Name files or folders inside it."
            )
        relative = full.relative_to(root).as_posix()
        if full.is_dir():
            folders.append(relative)
        else:
            files.add(relative)
    if folders:
        files.update(git.listed_files(root, folders))
    return sorted(files)
