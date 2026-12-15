"""Run regex rules on changed lines.

Each regex rule that applies to a changed file is run with ``re.search`` on
every changed line of that file, case-sensitive. Lines longer than
``MAX_LINE_CHARS`` characters are skipped. A match gives one finding per rule
and line, with the line as the quote and the rule's Do example as the
suggested fix.
"""

import re
from collections.abc import Iterable
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.checking.exceptions import layer_facts, lower_findings
from codetenet.checking.report import (
    CheckScope,
    Report,
    make_report,
    paths_without_rules,
    suggested_fix,
)
from codetenet.checking.suppress import apply_allowed_exceptions
from codetenet.errors import CodeTenetError
from codetenet.model import Change, ChangedFile, Finding, Rule
from codetenet.rules.layers import Layers
from codetenet.rules.select import FileRules, Selection

MAX_LINE_CHARS = 2000
"""Lines longer than this are skipped by regex rules."""


def compile_pattern(rule: Rule) -> re.Pattern[str]:
    """Return ``rule``'s compiled pattern. The rule must be a regex rule."""
    try:
        return re.compile(rule.pattern or "")
    except re.error as error:
        raise CodeTenetError(
            f"{rule.id}: the pattern is not a valid regular expression ({error}). "
            "Fix the rule file; `codetenet rules lint` shows every problem."
        ) from error


def regex_findings(root: Path, selection: Iterable[FileRules]) -> list[Finding]:
    """Return the findings of the regex rules on the changed lines.

    ``root`` is the repository root and ``selection`` the rules that apply to
    each changed file. Findings are in file order, then line order, then rule
    order. Allowed exceptions are not applied here.
    """
    patterns: dict[str, re.Pattern[str]] = {}
    findings: list[Finding] = []
    for file_rules in selection:
        rules = [rule for rule in file_rules.rules if rule.kind == "regex"]
        if not rules:
            continue
        for rule in rules:
            if rule.id not in patterns:
                patterns[rule.id] = compile_pattern(rule)
        lines = read_lines(root / file_rules.file.path)
        for first, last in file_rules.file.changed_lines:
            for number in range(first, min(last, len(lines)) + 1):
                findings += _line_findings(
                    file_rules.file, number, lines[number - 1], rules, patterns
                )
    return findings


def regex_rule_ids(
    selection: Iterable[FileRules],
) -> list[tuple[ChangedFile, frozenset[str]]]:
    """Return each changed file with the IDs of the regex rules that apply to it."""
    return [
        (
            file_rules.file,
            frozenset(rule.id for rule in file_rules.rules if rule.kind == "regex"),
        )
        for file_rules in selection
    ]


def regex_report(
    change: Change, selection: Selection, layers: Layers | None = None
) -> Report:
    """Run the regex rules on ``change``, apply recorded and allowed exceptions
    and report.

    ``layers`` gives the sources and the recorded exceptions; ``None`` with
    ``--rules-dir``. Only the exceptions for regex rules affect this check.
    """
    facts = layer_facts(layers, selection, ("regex",))
    findings = lower_findings(
        regex_findings(change.root, selection.files), facts.exceptions
    )
    checked = regex_rule_ids(selection.files)
    scope = CheckScope(
        base=change.base,
        merge_base=change.merge_base,
        files_checked=len(change.files),
        rules_checked=len(frozenset().union(*(ids for _file, ids in checked))),
        files_without_rules=paths_without_rules(checked),
    )
    suppression = apply_allowed_exceptions(change.root, checked, findings)
    return make_report(scope, suppression, layers=facts)


def _line_findings(
    file: ChangedFile,
    number: int,
    text: str,
    rules: list[Rule],
    patterns: dict[str, re.Pattern[str]],
) -> list[Finding]:
    if len(text) > MAX_LINE_CHARS:
        return []
    return [
        Finding(
            rule_id=rule.id,
            title=rule.title,
            severity=rule.severity,
            source="regex",
            file=file.path,
            line=number,
            quote=text.strip(),
            suggested_fix=suggested_fix(rule.do_examples, file.language),
            rule_source=rule.source,
        )
        for rule in rules
        if patterns[rule.id].search(text)
    ]
