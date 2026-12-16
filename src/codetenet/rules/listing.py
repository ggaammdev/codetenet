"""The output of ``codetenet rules list``: a table of the rules, or JSON.

Also the lines that list recorded exceptions, which the check's report uses
too, and the rules of rule sets in a rules repository for
``codetenet rules list --rule-set``.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from codetenet.errors import CodeTenetError
from codetenet.model import Rule, RuleException
from codetenet.rules.ruleset import (
    MANIFEST_NAME,
    RULES_FOLDER,
    load_rule_set,
    rule_set_prefix,
)

LOCKED_MARK = " (locked)"
EVERYWHERE = "everywhere"
SOURCE_HEADER = "SOURCE"
RULE_SET_HEADER = "RULE SET"


def rules_json(
    rules: Sequence[Rule], exceptions: Sequence[RuleException] = ()
) -> list[dict[str, Any]]:
    """Return the rules as ``rules list --json`` shows them.

    Each rule lists the recorded exceptions for it, in the config's order.
    """
    return [
        {
            **rule_summary(rule),
            "exceptions": [
                {
                    "action": exception.action,
                    "reason": exception.reason,
                    "paths": list(exception.paths),
                }
                for exception in exceptions
                if exception.rule == rule.id
            ],
        }
        for rule in rules
    ]


def list_lines(
    rules: list[Rule], shared: bool, exceptions: Sequence[RuleException] = ()
) -> list[str]:
    """Return what ``rules list`` prints: the table, then every recorded exception."""
    lines = rules_table(rules, shared)
    if exceptions:
        lines += ["", *exception_lines(exceptions)]
    return lines


def exception_lines(exceptions: Sequence[RuleException]) -> list[str]:
    """Return a ``Recorded exceptions (N):`` heading and a line for each exception.

    Each line holds the rule, the action, the paths (or ``everywhere``) and
    the reason.
    """
    return [
        f"Recorded exceptions ({len(exceptions)}):",
        *(
            f"  {exception.rule}  {exception.action}  "
            f"{', '.join(exception.paths) or EVERYWHERE}  {exception.reason}"
            for exception in exceptions
        ),
    ]


def rule_summary(rule: Rule) -> dict[str, Any]:
    """Return a rule as ``rules list --json`` shows it, without its exceptions."""
    return {
        "id": rule.id,
        "title": rule.title,
        "severity": rule.severity,
        "kind": rule.kind,
        "languages": list(rule.languages),
        "paths": list(rule.paths),
        "exclude": list(rule.exclude),
        "source": rule.source,
        "locked": rule.locked,
    }


def rule_set_rules(folders: Sequence[Path]) -> list[Rule]:
    """Load the rules of the rule sets in ``folders``, set by set.

    Each rule's ``source`` is its rule set's folder as messages name it
    (``rule_set_prefix``), and locked rules are marked. A rule set may have no
    rule yet. A folder given twice is listed once. Raises ``CodeTenetError``
    for a folder that doesn't exist and for the problems ``load_rule_set``
    stops at.
    """
    unique: dict[Path, Path] = {}
    for folder in folders:
        unique.setdefault(folder.resolve(), folder)
    rules: list[Rule] = []
    for folder in unique.values():
        if not folder.is_dir():
            raise CodeTenetError(
                f"The rule set folder {folder.as_posix()} does not exist. Pass the "
                f"folder that holds {MANIFEST_NAME} and the {RULES_FOLDER}/ folder."
            )
        source = rule_set_prefix(folder).as_posix()
        rules += load_rule_set(folder, source, allow_empty=True)
    return rules


def rule_sets_json(rules: Sequence[Rule]) -> list[dict[str, Any]]:
    """Return the rules of ``rule_set_rules`` as ``rules list --rule-set --json``
    shows them: as ``rules list --json`` without ``source`` and
    ``exceptions``, and with ``rule_set``, the rule set's folder."""
    return [
        {
            ("rule_set" if key == "source" else key): value
            for key, value in rule_summary(rule).items()
        }
        for rule in rules
    ]


def rules_table(
    rules: list[Rule], shared: bool = False, source_header: str = SOURCE_HEADER
) -> list[str]:
    """Return the rules as the lines of a table with ID, title, severity, kind
    and scope.

    With ``shared`` (the config has sources, or the rules come from rule sets),
    a column headed ``source_header`` comes before the scope, with each rule's
    ``source`` and ``(locked)`` after the source of a locked rule.
    """
    header = ("ID", "TITLE", "SEVERITY", "KIND", *((source_header,) if shared else ()))
    rows = [(*header, "SCOPE")]
    rows += [
        (
            rule.id,
            rule.title,
            rule.severity,
            rule.kind,
            *((_source_text(rule),) if shared else ()),
            _scope_text(rule),
        )
        for rule in rules
    ]
    widths = [max(len(row[column]) for row in rows) for column in range(len(header))]
    return [
        "  ".join([*(cell.ljust(width) for cell, width in zip(row, widths)), row[-1]])
        for row in rows
    ]


def _source_text(rule: Rule) -> str:
    return rule.source + (LOCKED_MARK if rule.locked else "")


def _scope_text(rule: Rule) -> str:
    parts = [
        f"{name}: {', '.join(values)}"
        for name, values in (
            ("languages", rule.languages),
            ("paths", rule.paths),
            ("exclude", rule.exclude),
        )
        if values
    ]
    return "; ".join(parts) or EVERYWHERE
