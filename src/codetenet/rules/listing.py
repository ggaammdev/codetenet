"""The output of ``codetenet rules list``: a table of the rules, or JSON."""

from typing import Any

from codetenet.model import Rule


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
    }


def rules_table(rules: list[Rule]) -> list[str]:
    """Return the rules as the lines of a table with ID, title, severity, kind
    and scope."""
    rows = [("ID", "TITLE", "SEVERITY", "KIND", "SCOPE")]
    rows += [
        (rule.id, rule.title, rule.severity, rule.kind, _scope_text(rule))
        for rule in rules
    ]
    widths = [max(len(row[column]) for row in rows) for column in range(4)]
    return [
        "  ".join([*(cell.ljust(width) for cell, width in zip(row, widths)), row[4]])
        for row in rows
    ]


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
