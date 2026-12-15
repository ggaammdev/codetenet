"""The output of ``codetenet rules list``: a table of the rules, or JSON.

Also the lines that list recorded exceptions, which the check's report uses
too.
"""

from collections.abc import Sequence
from typing import Any

from codetenet.model import Rule, RuleException

LOCKED_MARK = " (locked)"
EVERYWHERE = "everywhere"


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


def rules_table(rules: list[Rule], shared: bool = False) -> list[str]:
    """Return the rules as the lines of a table with ID, title, severity, kind
    and scope.

    With ``shared`` (the config has sources), a source column comes before the
    scope, with ``(locked)`` after the source of a locked rule.
    """
    header = ("ID", "TITLE", "SEVERITY", "KIND", *(("SOURCE",) if shared else ()))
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
