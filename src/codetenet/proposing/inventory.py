"""Gather the facts a survey reports about a repository.

The surveyed files are the ones git lists, tracked and untracked but not
ignored, without the files every check skips: the default excludes, the
``exclude`` setting, anything under ``.codetenet/``, symlinks and missing
files. A survey needs a git repository, like every other command.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import pathspec

from codetenet.change import git
from codetenet.change.config import load_config
from codetenet.change.files import (
    exclude_spec,
    language_for,
    read_lines,
    skip_reason,
)
from codetenet.errors import CodeTenetError
from codetenet.model import Rule
from codetenet.proposing.lint_settings import SettingsFile, find_settings
from codetenet.proposing.sample import SourceFile, choose_sample
from codetenet.rules.layers import load_shared_rules
from codetenet.rules.lint import Problem
from codetenet.rules.loader import (
    display_path,
    load_rule_file,
    rule_files,
    rules_dir_prefix,
)

GUIDELINE_NAMES = frozenset(
    {
        "agents.md",
        "claude.md",
        "contributing",
        "contributing.md",
        "contributing.rst",
        "contributing.txt",
        "copilot-instructions.md",
        ".cursorrules",
    }
)
"""File names (lowercase) of guideline documents, in any folder."""
GUIDELINE_WORDS = ("style", "convention", "guideline", "standard")
"""A document at the root or in a ``docs`` folder with one of these words in
its name is a guideline document."""
GUIDELINE_FOLDERS = ("docs", "doc")
GUIDELINE_RULE_FOLDERS = (".cursor/rules/", ".github/instructions/")
DOC_SUFFIXES = (".md", ".mdc", ".rst", ".txt", ".adoc")


@dataclass(frozen=True)
class GuidelineDoc:
    """A document that may describe the repository's conventions."""

    path: str
    lines: int


@dataclass(frozen=True)
class ExistingRules:
    """The rules in the repository's rules folder, and the shared rules.

    ``folder`` is the rules folder relative to the repository root, or ``None``
    when there is none. ``broken`` lists the rule files that could not be read.
    ``shared`` holds the rules of the config's sources, each with its source.
    """

    folder: str | None
    rules: tuple[Rule, ...]
    broken: tuple[Problem, ...]
    shared: tuple[Rule, ...] = ()

    @property
    def count(self) -> int:
        """The number of rules, the shared ones included."""
        return len(self.rules) + len(self.shared)


@dataclass(frozen=True)
class Survey:
    """The facts about a repository that ``survey.md`` reports."""

    root: Path
    files: tuple[str, ...]
    """Every surveyed file, relative to the root, with forward slashes."""
    sources: tuple[SourceFile, ...]
    """The surveyed files in a supported language that a check would read."""
    settings: tuple[SettingsFile, ...]
    guidelines: tuple[GuidelineDoc, ...]
    rules: ExistingRules
    sample: tuple[SourceFile, ...]


def survey_repository(start: Path) -> Survey:
    """Gather the facts about the git repository that holds ``start``."""
    root = git.repo_root(start)
    return gather_survey(root, load_config(start, root).exclude, existing_rules(start))


def gather_survey(root: Path, exclude: Sequence[str], rules: ExistingRules) -> Survey:
    """Gather the facts about the git repository at ``root``.

    ``exclude`` holds the config's ``exclude`` globs, and ``rules`` the rules
    the survey lists.
    """
    excludes = exclude_spec(exclude)
    files = [path for path in git.listed_files(root, []) if _kept(root, path, excludes)]
    sources = _source_files(root, files, excludes)
    return Survey(
        root=root,
        files=tuple(files),
        sources=tuple(sources),
        settings=tuple(find_settings(root, files)),
        guidelines=tuple(
            GuidelineDoc(path, len(read_lines(root / path)))
            for path in files
            if is_guideline(path)
        ),
        rules=rules,
        sample=tuple(choose_sample(sources)),
    )


def _kept(root: Path, path: str, excludes: pathspec.PathSpec) -> bool:
    full = root / path
    return not excludes.match_file(path) and not full.is_symlink() and full.is_file()


def _source_files(
    root: Path, files: Sequence[str], excludes: pathspec.PathSpec
) -> list[SourceFile]:
    sources = []
    for path in files:
        language = language_for(path)
        if language is not None and skip_reason(root, path, excludes) is None:
            sources.append(SourceFile(path, language, len(read_lines(root / path))))
    return sources


def is_guideline(path: str) -> bool:
    """Return whether ``path`` names a guideline document, by its name and folder."""
    pure = PurePosixPath(path)
    if pure.name.lower() in GUIDELINE_NAMES:
        return True
    if pure.suffix.lower() not in DOC_SUFFIXES:
        return False
    if any(f"/{folder}" in f"/{path}" for folder in GUIDELINE_RULE_FOLDERS):
        return True
    folders = [part.lower() for part in pure.parts[:-1]]
    in_docs = not folders or any(part in GUIDELINE_FOLDERS for part in folders)
    return in_docs and any(word in pure.stem.lower() for word in GUIDELINE_WORDS)


def existing_rules(start: Path) -> ExistingRules:
    """Return the rules of every layer found from ``start``, as checks find them.

    The shared rules are loaded as for a check, so the survey stops when they
    don't match the lock. A rule file of the repository's own that can't be
    read is listed in ``broken`` with the reason, instead of stopping the
    survey.
    """
    shared = load_shared_rules(start)
    rules_dir = shared.own_rules_dir(start)
    if rules_dir is None:
        return ExistingRules(folder=None, rules=(), broken=(), shared=shared.rules)
    return replace(folder_rules(rules_dir), shared=shared.rules)


def folder_rules(rules_dir: Path) -> ExistingRules:
    """Return the rules of the rule files under ``rules_dir``, a folder that exists.

    A rule file that can't be read is listed in ``broken`` with the reason.
    ``folder`` is the folder relative to the git root, with forward slashes.
    """
    prefix = rules_dir_prefix(rules_dir)
    rules: list[Rule] = []
    broken: list[Problem] = []
    for path in rule_files(rules_dir):
        try:
            rules.append(load_rule_file(path, rules_dir, prefix))
        except CodeTenetError as error:
            where = display_path(path, rules_dir, prefix)
            broken.append(Problem(where, str(error).removeprefix(f"{where}: ")))
    return ExistingRules(
        folder=prefix.as_posix(), rules=tuple(rules), broken=tuple(broken)
    )
