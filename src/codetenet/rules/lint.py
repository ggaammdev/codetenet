"""Validate rule files.

``lint_rules`` collects every problem in a rules folder instead of stopping at
the first: what the loader validates, whether a regex compiles and matches its
own examples, duplicate IDs and unknown language IDs.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from codetenet.errors import CodeTenetError
from codetenet.model import LANGUAGE_EXTENSIONS, Rule
from codetenet.rules.loader import (
    display_path,
    load_rule_file,
    rule_files,
    rules_dir_prefix,
)


@dataclass(frozen=True)
class Problem:
    """One problem in a rule file."""

    file: str
    """The file's path relative to the repository root, with forward slashes.

    Relative to the rules folder when it is not inside a git repository.
    """
    reason: str
    """What is wrong and what to do about it."""


def lint_rules(rules_dir: Path) -> list[Problem]:
    """Return every problem in the rule files under ``rules_dir``.

    Raises ``CodeTenetError`` only when the folder itself doesn't exist.
    """
    return lint_files(rule_files(rules_dir), rules_dir)


def lint_files(paths: Sequence[Path], rules_dir: Path) -> list[Problem]:
    """Return every problem in the rule files ``paths``, which lie under ``rules_dir``.

    The checks are those of ``lint_rules``; duplicate IDs are looked for among
    ``paths`` only.
    """
    return lint_and_load(paths, rules_dir)[0]


def lint_and_load(
    paths: Sequence[Path], rules_dir: Path, prefix: Path | None = None
) -> tuple[list[Problem], list[Rule]]:
    """Lint the rule files ``paths`` like ``lint_files``, and return the problems
    together with every rule that could be loaded.

    ``prefix`` is the rules folder's path in messages; by default
    ``rules_dir_prefix(rules_dir)``.
    """
    problems: list[Problem] = []
    rules: list[Rule] = []
    seen_ids: dict[str, str] = {}
    if prefix is None:
        prefix = rules_dir_prefix(rules_dir)
    for path in paths:
        where = display_path(path, rules_dir, prefix)
        try:
            rule = load_rule_file(path, rules_dir, prefix)
        except CodeTenetError as error:
            problems.append(error_problem(error, where))
            continue
        rules.append(rule)
        reasons = _duplicate_id(rule, where, seen_ids)
        reasons += _unknown_languages(rule)
        reasons += _pattern_problems(rule)
        problems.extend(Problem(where, reason) for reason in reasons)
    return problems, rules


def load_each(rules_dir: Path) -> tuple[list[Rule], list[Problem]]:
    """Load each rule file under ``rules_dir``, a folder that exists.

    Returns the rules that load, sorted by path, and for each file that
    doesn't, a problem with the loader's message, so that one broken file
    doesn't hide the others.
    """
    prefix = rules_dir_prefix(rules_dir)
    rules: list[Rule] = []
    broken: list[Problem] = []
    for path in rule_files(rules_dir):
        try:
            rules.append(load_rule_file(path, rules_dir, prefix))
        except CodeTenetError as error:
            broken.append(error_problem(error, display_path(path, rules_dir, prefix)))
    return rules, broken


def error_problem(error: CodeTenetError, where: str) -> Problem:
    """Turn a ``CodeTenetError`` about the file ``where`` into a problem."""
    return Problem(where, str(error).removeprefix(f"{where}: "))


def _duplicate_id(rule: Rule, where: str, seen_ids: dict[str, str]) -> list[str]:
    first = seen_ids.setdefault(rule.id, where)
    if first == where:
        return []
    return [
        f"the id '{rule.id}' is already used by {first}. Give each rule its own id."
    ]


def _unknown_languages(rule: Rule) -> list[str]:
    known = ", ".join(LANGUAGE_EXTENSIONS)
    return [
        f"unknown language '{language}'. Use one of: {known}."
        for language in rule.languages
        if language not in LANGUAGE_EXTENSIONS
    ]


def _pattern_problems(rule: Rule) -> list[str]:
    if rule.pattern is None:
        return []
    try:
        regex = re.compile(rule.pattern)
    except re.error as error:
        return [f"the pattern '{rule.pattern}' is not a valid regex: {error}."]
    reasons = [
        f"the pattern '{rule.pattern}' matches no line of Don't example {number}. "
        "Fix the pattern or the example."
        for number, example in enumerate(rule.dont_examples, start=1)
        if _matching_line(regex, example.code) is None
    ]
    for number, example in enumerate(rule.do_examples, start=1):
        line = _matching_line(regex, example.code)
        if line is not None:
            reasons.append(
                f"the pattern '{rule.pattern}' matches Do example {number} "
                f"on the line '{line.strip()}'. Fix the pattern or the example."
            )
    return reasons


def _matching_line(regex: re.Pattern[str], example: str) -> str | None:
    """Return the first line of ``example`` the regex finds a match in."""
    for line in example.splitlines():
        if regex.search(line):
            return line
    return None
