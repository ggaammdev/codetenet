"""Try rules on whole repositories: ``codetenet rules try``.

The rule files of one folder (often drafts) are loaded as ``--rules-dir``
loads them: no layers and no recorded exceptions. Each regex rule is run on
the files that a check with ``--paths <root>`` covers, in the current
repository or in each repository named with ``--repo``, with the usual skips
and the repository's ``exclude`` setting. A rule's own scope (``languages``,
``paths``, ``exclude``) applies as in a check, and so do allow comments: a
line that a ``codetenet: allow`` comment with a reason covers is not counted
as flagged, but counted apart, so nothing is hidden.

A rule file that doesn't load is named with the loader's message and left
out, so that one broken draft doesn't hide where the others would flag code.
When no file loads, there is nothing to try, and that is an error.

AI rules are listed, not counted. The counts are not findings: nothing is
reported, and no file is written, in the tried repositories or anywhere else.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from codetenet.change import git
from codetenet.change.config import load_config
from codetenet.change.files import repository_files
from codetenet.change.repositories import check_names, repository_root
from codetenet.checking.regex_check import regex_findings, regex_rule_ids
from codetenet.checking.suppress import apply_allowed_exceptions
from codetenet.errors import CodeTenetError
from codetenet.model import ChangedFile, Finding, Rule
from codetenet.rules.lint import Problem, load_each
from codetenet.rules.select import select_rules

SHOWN_PLACES = 5
"""The text output shows this many places per rule and repository."""
AI_NOT_COUNTED = "AI rule: not counted"


@dataclass(frozen=True)
class TriedRepository:
    """A repository the rules were tried on, and its files."""

    name: str
    """The last part of its path."""
    root: Path
    files: tuple[ChangedFile, ...]
    config_problem: str | None = None
    """Why its ``.codetenet/config.toml`` couldn't be read, so its ``exclude``
    setting was not applied; or ``None``."""


@dataclass(frozen=True)
class RuleCount:
    """What one regex rule flags in one repository."""

    repository: str
    files_in_scope: int
    """The repository's files that the rule's scope matches."""
    flagged: tuple[str, ...]
    """Each flagged line as ``path:line``, in file and line order."""
    allowed: tuple[str, ...]
    """The lines the rule would flag that an allow comment covers."""


@dataclass(frozen=True)
class TriedRule:
    """A rule and its count in each repository; no counts for an AI rule."""

    rule: Rule
    counts: tuple[RuleCount, ...]


@dataclass(frozen=True)
class TryResult:
    """What ``codetenet rules try`` found."""

    rules_dir: Path
    """The folder as it was given."""
    repositories: tuple[TriedRepository, ...]
    rules: tuple[TriedRule, ...]
    broken: tuple[Problem, ...] = ()
    """The rule files that don't load, each with the loader's message; they
    were not tried."""


def try_rules(start: Path, rules_dir: Path, repos: Sequence[Path]) -> TryResult:
    """Count the lines the regex rules in ``rules_dir`` flag in each repository.

    ``repos`` are the ``--repo`` paths, relative to ``start``; without any,
    the rules are tried on the repository that holds ``start``. A rule file
    that doesn't load is kept in ``broken`` and not tried. Raises
    ``CodeTenetError`` when the folder holds no rule file, when none of its
    files loads, or when a repository path is wrong.
    """
    rules, broken = _load(rules_dir)
    repositories = [_tried(where, root) for where, root in _roots(start, repos)]
    regex = [rule for rule in rules if rule.kind == "regex"]
    counts = [_counts(repository, regex) for repository in repositories]
    tried = [
        TriedRule(
            rule,
            tuple(by_rule[rule.id] for by_rule in counts)
            if rule.kind == "regex"
            else (),
        )
        for rule in rules
    ]
    return TryResult(rules_dir, tuple(repositories), tuple(tried), tuple(broken))


def try_lines(result: TryResult) -> list[str]:
    """Return the text output: the rule files that don't load, the
    repositories, then each rule's counts."""
    regex = sum(1 for tried in result.rules if tried.rule.kind == "regex")
    head = (
        f"Tried {len(result.rules)} rule(s) from {result.rules_dir.as_posix()}: "
        f"{regex} regex rule(s) counted, {len(result.rules) - regex} AI rule(s) "
        "not counted."
    )
    if result.broken:
        head += f" {len(result.broken)} rule file(s) don't load and were not tried."
    lines = [
        head,
        *(
            f"Warning: {problem.file} doesn't load, so it was not tried: "
            f"{problem.reason}"
            for problem in result.broken
        ),
        "Repositories:",
        *(
            f"  {repository.name}: {repository.root}, {len(repository.files)} file(s)"
            for repository in result.repositories
        ),
        *(
            f"Warning: {repository.name}: its .codetenet/config.toml could not be "
            f"read, so its exclude setting was not applied. {repository.config_problem}"
            for repository in result.repositories
            if repository.config_problem
        ),
        "",
    ]
    for tried in result.rules:
        if not tried.counts:
            lines.append(f"{tried.rule.id}: {AI_NOT_COUNTED}")
            continue
        lines.append(f"{tried.rule.id}:")
        for count in tried.counts:
            lines += _count_lines(count)
    lines += [
        "",
        "These counts are not findings: rules try reports nothing and changes no file.",
    ]
    return lines


def try_json(result: TryResult) -> dict[str, Any]:
    """Return the JSON output, with every place."""
    return {
        "rules_dir": str(result.rules_dir.resolve()),
        "broken": [
            {"path": problem.file, "problem": problem.reason}
            for problem in result.broken
        ],
        "repositories": [
            {
                "name": repository.name,
                "path": str(repository.root),
                "files": len(repository.files),
                "config_problem": repository.config_problem,
            }
            for repository in result.repositories
        ],
        "rules": [
            {
                "id": tried.rule.id,
                "title": tried.rule.title,
                "severity": tried.rule.severity,
                "kind": tried.rule.kind,
                "counted": tried.rule.kind == "regex",
                "repositories": [
                    {
                        "name": count.repository,
                        "files_in_scope": count.files_in_scope,
                        "flagged": len(count.flagged),
                        "places": list(count.flagged),
                        "allowed": len(count.allowed),
                        "allowed_places": list(count.allowed),
                    }
                    for count in tried.counts
                ],
            }
            for tried in result.rules
        ],
    }


def _load(rules_dir: Path) -> tuple[list[Rule], list[Problem]]:
    """Load each rule file in ``rules_dir``, keeping the ones that don't load apart.

    Raises ``CodeTenetError`` when the folder holds no rule file, or none loads.
    """
    rules, broken = load_each(rules_dir)
    shown = rules_dir.as_posix()
    if not rules and not broken:
        raise CodeTenetError(
            f"{shown} holds no rule file, so there is nothing to try. Pass the "
            "folder that holds the rules or drafts with --rules-dir."
        )
    if not rules:
        raise CodeTenetError(
            f"No rule file in {shown} loads, so there is nothing to try. Fix them "
            f"first; codetenet rules lint --rules-dir {shown} names every problem:"
            + "".join(f"\n  - {problem.file}: {problem.reason}" for problem in broken)
        )
    return rules, broken


def _roots(start: Path, repos: Sequence[Path]) -> list[tuple[Path, Path]]:
    """Return, for each repository, where its config is looked for and its root."""
    if not repos:
        return [(start, git.repo_root(start))]
    roots = [repository_root(start, path) for path in repos]
    check_names(roots)
    return [(root, root) for root in roots]


def _tried(config_start: Path, root: Path) -> TriedRepository:
    """Return the repository at ``root`` with the files a check of it covers.

    When its config can't be read, its ``exclude`` setting is left out and the
    problem is kept, so that one repository's config doesn't stop the try.
    """
    try:
        exclude = load_config(config_start, root).exclude
    except CodeTenetError as error:
        files = repository_files(root)
        return TriedRepository(root.name, root, tuple(files), str(error))
    return TriedRepository(root.name, root, tuple(repository_files(root, exclude)))


def _counts(repository: TriedRepository, rules: list[Rule]) -> dict[str, RuleCount]:
    """Return the count of each regex rule of ``rules`` in ``repository``."""
    selection = select_rules(rules, repository.files)
    findings = regex_findings(repository.root, selection.files)
    checked = regex_rule_ids(selection.files)
    kept = apply_allowed_exceptions(repository.root, checked, findings).findings
    kept_keys = {_key(finding) for finding in kept}
    in_scope = {rule.id: 0 for rule in rules}
    for file_rules in selection.files:
        for rule in file_rules.rules:
            in_scope[rule.id] += 1
    return {
        rule.id: RuleCount(
            repository=repository.name,
            files_in_scope=in_scope[rule.id],
            flagged=_places(kept, rule.id),
            allowed=_places(
                [finding for finding in findings if _key(finding) not in kept_keys],
                rule.id,
            ),
        )
        for rule in rules
    }


def _key(finding: Finding) -> tuple[str, str, int]:
    return finding.rule_id, finding.file, finding.line


def _places(findings: Sequence[Finding], rule_id: str) -> tuple[str, ...]:
    return tuple(
        f"{finding.file}:{finding.line}"
        for finding in findings
        if finding.rule_id == rule_id
    )


def _count_lines(count: RuleCount) -> list[str]:
    head = (
        f"  {count.repository}: {len(count.flagged)} flagged line(s) in "
        f"{count.files_in_scope} file(s) in the rule's scope"
    )
    if count.allowed:
        head += (
            f"; {len(count.allowed)} more line(s) allowed by codetenet: allow comments"
        )
    lines = [head, *(f"    {place}" for place in count.flagged[:SHOWN_PLACES])]
    hidden = len(count.flagged) - SHOWN_PLACES
    if hidden > 0:
        lines.append(f"    and {hidden} more; --json lists every place")
    return lines
