"""Checks across the layers: the shared rule sets and the repository's own rules.

A rule ID may be in one layer only, and a repository's own rule can't have the
ID of a shared rule. A recorded exception (``[[exceptions]]`` in the config)
needs the rules of every layer: its rule must be a shared rule, not one of the
repository's own, and not locked; and ``should`` lowers only a ``must`` rule.
``.codetenet/config.toml`` itself checks an exception's own settings.
"""

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from codetenet.model import Rule, RuleException
from codetenet.rules.lint import Problem
from codetenet.rules.loader import RULES_DIR_PARTS, rule_files
from codetenet.rules.sources import CONFIG_FILE


def own_rule_files(root: Path) -> dict[str, str]:
    """Return the IDs of the repository's own rules with their files.

    The IDs come from the files' paths under ``.codetenet/rules/``, so a rule
    file that doesn't load still counts. The files are relative to ``root``,
    with forward slashes. No rules folder means no rules.
    """
    rules_dir = root.joinpath(*RULES_DIR_PARTS)
    if not rules_dir.is_dir():
        return {}
    return {
        path.relative_to(rules_dir).with_suffix("").as_posix(): (
            path.relative_to(root).as_posix()
        )
        for path in rule_files(rules_dir)
    }


def repository_clashes(
    shared: Iterable[tuple[str, str]], own: Mapping[str, str]
) -> list[Problem]:
    """Return a problem for each of the repository's own rules whose ID a shared
    rule has.

    ``shared`` holds ``(rule ID, file)`` pairs of the shared rules, ``own``
    the repository's rule IDs with their files.
    """
    first: dict[str, str] = {}
    for rule_id, where in shared:
        first.setdefault(rule_id, where)
    return [
        Problem(
            file,
            f"the id '{rule_id}' is also used by the shared rule {first[rule_id]}. "
            "A repository's own rule can't have the ID of a shared rule: rename or "
            f"remove {file}. To change how the shared rule applies here, record an "
            f"exception in {CONFIG_FILE}.",
        )
        for rule_id, file in own.items()
        if rule_id in first
    ]


def exception_problems(
    exceptions: Sequence[RuleException],
    shared: Iterable[Rule],
    repository_ids: Iterable[str],
) -> list[Problem]:
    """Return a problem for each exception its rule can't take.

    ``shared`` holds the rules of every source and ``repository_ids`` the IDs
    of the repository's own rules. Problems name the config file and the
    exception's entry number.
    """
    by_id = {rule.id: rule for rule in shared}
    own = set(repository_ids)
    problems: list[Problem] = []
    for number, exception in enumerate(exceptions, start=1):
        reason = _reason(exception, by_id.get(exception.rule), exception.rule in own)
        if reason is not None:
            problems.append(
                Problem(CONFIG_FILE, f"[[exceptions]] entry {number}: {reason}")
            )
    return problems


def _reason(exception: RuleException, rule: Rule | None, own: bool) -> str | None:
    name = exception.rule
    if rule is None and own:
        return (
            f'rule "{name}" is one of the repository\'s own rules in '
            ".codetenet/rules/. Exceptions are only for shared rules: change the "
            "rule file itself, and remove the exception."
        )
    if rule is None:
        return (
            f'rule "{name}" is not a rule of any source. Correct the rule ID, or '
            "remove the exception."
        )
    if rule.locked:
        return (
            f'rule "{name}" is locked by the source "{rule.source}", so no '
            "exception can switch it off or lower it. Remove the exception; a "
            "codetenet: allow comment can still allow a single line."
        )
    if exception.action == "should" and rule.severity == "should":
        return (
            f'action "should" lowers a must rule, and "{name}" is already a '
            'should rule. Remove the exception, or use action = "off".'
        )
    return None
