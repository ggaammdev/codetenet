"""Select the rules whose scope matches the changed files.

A rule applies to a changed file when all three parts of its scope match:

- ``languages``: the file's language is one of them. A rule without
  ``languages`` applies to every text file, also to files with no known
  language.
- ``paths``: the file's path matches one of the globs. A rule without
  ``paths`` applies everywhere.
- ``exclude``: the file's path matches none of the globs.

A shared rule also needs the file to match its source's ``paths`` in
``.codetenet/config.toml``, when the source has them.

Globs follow ``.gitignore`` syntax and are matched against the file's path
relative to the repository root, with forward slashes.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import pathspec

from codetenet.errors import CodeTenetError
from codetenet.model import ChangedFile, Rule, Source


@dataclass(frozen=True)
class FileRules:
    """A changed file and the rules that apply to it, in rule order."""

    file: ChangedFile
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class Selection:
    """The rules that apply to each changed file of a change.

    ``files`` keeps the order of the changed files, including files that no
    rule applies to. ``unused`` holds the rules that apply to no changed file.
    """

    files: tuple[FileRules, ...]
    unused: tuple[Rule, ...]


class RuleScope:
    """A rule's scope with its globs compiled once, to match many files.

    ``limit`` holds the ``paths`` of the rule's source, if it has them.
    """

    def __init__(self, rule: Rule, limit: pathspec.GitIgnoreSpec | None = None) -> None:
        self.rule = rule
        self._limit = limit
        self._languages = frozenset(rule.languages)
        self._paths = _compile(rule, "paths", rule.paths)
        self._exclude = _compile(rule, "exclude", rule.exclude)

    def matches(self, path: str, language: str | None) -> bool:
        """Return whether the rule applies to the file at ``path``."""
        if self._limit is not None and not self._limit.match_file(path):
            return False
        if self._languages and language not in self._languages:
            return False
        if self._paths is not None and not self._paths.match_file(path):
            return False
        return self._exclude is None or not self._exclude.match_file(path)


def _compile(
    rule: Rule, field: str, globs: Sequence[str]
) -> pathspec.GitIgnoreSpec | None:
    if not globs:
        return None
    try:
        return pathspec.GitIgnoreSpec.from_lines(globs)
    except ValueError as error:
        raise CodeTenetError(
            f"{rule.id}: a glob in {field} is not valid .gitignore syntax "
            f"({error}). Fix the rule file."
        ) from error


def applies_to(rule: Rule, file: ChangedFile) -> bool:
    """Return whether ``rule``'s scope matches ``file``."""
    return RuleScope(rule).matches(file.path, file.language)


def source_limits(sources: Iterable[Source]) -> dict[str, pathspec.GitIgnoreSpec]:
    """Return the compiled ``paths`` of each source that has them, by name."""
    return {
        source.name: pathspec.GitIgnoreSpec.from_lines(source.paths)
        for source in sources
        if source.paths
    }


def select_rules(
    rules: Iterable[Rule], files: Iterable[ChangedFile], sources: Iterable[Source] = ()
) -> Selection:
    """Return, for each changed file, the rules whose scope matches it.

    ``sources`` are the config's sources: a rule of one with ``paths``
    applies only to files that match them.
    """
    limits = source_limits(sources)
    scopes = [RuleScope(rule, limits.get(rule.source)) for rule in rules]
    selected = tuple(
        FileRules(
            file=file,
            rules=tuple(
                scope.rule
                for scope in scopes
                if scope.matches(file.path, file.language)
            ),
        )
        for file in files
    )
    used = {rule.id for file_rules in selected for rule in file_rules.rules}
    unused = tuple(scope.rule for scope in scopes if scope.rule.id not in used)
    return Selection(files=selected, unused=unused)
