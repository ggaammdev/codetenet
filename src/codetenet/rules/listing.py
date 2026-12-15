"""The output of ``codetenet rules list``: a table of the rules, or JSON."""

from typing import Any

from codetenet.model import Rule

LOCKED_MARK = " (locked)"


def rule_summary(rule: Rule) -> dict[str, Any]:
    """Return a rule as ``rules list --json`` shows it."""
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
    return "; ".join(parts) or "everywhere"
