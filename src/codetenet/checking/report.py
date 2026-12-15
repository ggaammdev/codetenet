"""Merge findings and build the final report.

The same report serves ``codetenet check`` (regex findings only) and the
final report of ``codetenet verify`` (regex and verified AI findings). It is
shown as text, grouped by file, or as JSON with the same content. Each
finding carries a suggested fix: one of its rule's Do examples, trimmed.
CodeTenet only shows it; it never changes the developer's code. With shared
rule sets, the report also names each finding's rule set, the recorded
exceptions that affected the check, and the rule sets' tags
(``checking/exceptions.py``).
"""

import textwrap
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from codetenet.checking.exceptions import (
    LayerFacts,
    exceptions_json,
    recorded_lines,
    rule_sets_lines,
    source_mark,
    sources_json,
)
from codetenet.checking.suppress import AllowedException, IgnoredAllow, Suppression
from codetenet.model import (
    LANGUAGE_EXTENSIONS,
    SEVERITIES,
    ChangedFile,
    CodeExample,
    Finding,
)

SUGGESTED_FIX_MAX_LINES = 8
"""A suggested fix shows at most this many lines, the trim mark included."""

TRIM_MARK = "\u2026"
"""The last line of a suggested fix that was cut short: an ellipsis."""

MAX_LISTED_FILES = 20
"""The text report lists at most this many changed files that no rule was
checked on; the JSON report lists them all."""


def paths_without_rules(
    checked: Iterable[tuple[ChangedFile, frozenset[str]]],
) -> tuple[str, ...]:
    """Return the paths of the changed files no checked rule applied to.

    Files in a supported language come first, so the text report, which lists
    only the first ``MAX_LISTED_FILES``, never hides code behind documents.
    """
    files = [file for file, rule_ids in checked if not rule_ids]
    files.sort(key=lambda file: (file.language is None, file.path))
    return tuple(file.path for file in files)


@dataclass(frozen=True)
class CheckScope:
    """What a check covered.

    ``base`` and ``merge_base`` describe the change (``None`` with
    ``--paths``). ``files_checked`` counts the changed files and
    ``rules_checked`` the rules that applied to at least one of them.
    ``files_without_rules`` lists the changed files that none of the checked
    rules applied to, as ``paths_without_rules`` orders them: files in a
    supported language first, each group by path.
    """

    base: str | None
    merge_base: str | None
    files_checked: int
    rules_checked: int
    files_without_rules: tuple[str, ...] = ()

    @property
    def files_with_rules(self) -> int:
        """The number of changed files that at least one checked rule applied to."""
        return self.files_checked - len(self.files_without_rules)


@dataclass(frozen=True)
class Report:
    """The result of a check.

    ``findings`` are sorted, without duplicates and without the findings
    that allow comments silence. ``allowed`` and ``ignored_allows`` list every
    allow comment in the change, with and without a reason, whether or not it
    silenced a finding. ``dropped`` counts AI findings the verification
    dropped, by reason. ``layers`` holds the sources and the recorded
    exceptions that affected the check.
    """

    scope: CheckScope
    findings: tuple[Finding, ...]
    allowed: tuple[AllowedException, ...] = ()
    ignored_allows: tuple[IgnoredAllow, ...] = ()
    dropped: Mapping[str, int] = field(default_factory=dict)
    layers: LayerFacts = field(default_factory=LayerFacts)

    @property
    def has_must(self) -> bool:
        """Whether at least one finding is a ``must`` violation."""
        return any(finding.severity == "must" for finding in self.findings)


def sort_findings(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    """Return ``findings`` without duplicates, sorted by file, line and rule.

    Two findings are duplicates when they have the same rule, file and line;
    the first one is kept.
    """
    unique: dict[tuple[str, str, int], Finding] = {}
    for finding in findings:
        unique.setdefault((finding.rule_id, finding.file, finding.line), finding)
    return tuple(sorted(unique.values(), key=_position))


def make_report(
    scope: CheckScope,
    suppression: Suppression,
    dropped: Mapping[str, int] | None = None,
    layers: LayerFacts | None = None,
) -> Report:
    """Build a report from the findings left after allowed exceptions."""
    return Report(
        scope=scope,
        findings=sort_findings(suppression.findings),
        allowed=tuple(sorted(suppression.allowed, key=_comment_position)),
        ignored_allows=tuple(sorted(suppression.ignored, key=_comment_position)),
        dropped=dict(dropped or {}),
        layers=layers or LayerFacts(),
    )


def suggested_fix(
    examples: Sequence[CodeExample], language: str | None
) -> CodeExample | None:
    """Return the Do example to show as a finding's fix, trimmed for the report.

    ``examples`` are the rule's Do examples and ``language`` the language ID
    of the finding's file. The first example whose language tag names that
    language (its ID, or one of its extensions without the dot) is chosen,
    else the first example. Blank lines at either end and common indentation
    are removed, and an example longer than ``SUGGESTED_FIX_MAX_LINES`` lines
    keeps its first lines and ends with ``TRIM_MARK``.
    """
    if not examples:
        return None
    chosen = next(
        (
            example
            for example in examples
            if language is not None and _tag_language(example.language) == language
        ),
        examples[0],
    )
    lines = textwrap.dedent(chosen.code).strip("\n").split("\n")
    if len(lines) > SUGGESTED_FIX_MAX_LINES:
        lines = [*lines[: SUGGESTED_FIX_MAX_LINES - 1], TRIM_MARK]
    return CodeExample(language=chosen.language, code="\n".join(lines))


def _tag_language(tag: str) -> str | None:
    tag = tag.casefold()
    for language, extensions in LANGUAGE_EXTENSIONS.items():
        if tag == language or f".{tag}" in extensions:
            return language
    return None


def example_json(example: CodeExample) -> dict[str, str]:
    """Return a code example as it appears in JSON files."""
    return {"language": example.language, "code": example.code}


def _position(finding: Finding) -> tuple[str, int, str]:
    return finding.file, finding.line, finding.rule_id


def _comment_position(item: AllowedException | IgnoredAllow) -> tuple[str, int, str]:
    return item.file, item.line, item.rule_id


def _severity_counts(findings: Iterable[Finding]) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def _rule_counts(findings: Iterable[Finding]) -> dict[str, int]:
    """Return the number of findings per rule ID, for the rules with findings."""
    return dict(sorted(Counter(finding.rule_id for finding in findings).items()))


def finding_json(finding: Finding) -> dict[str, object]:
    """Return a finding as it appears in the JSON report."""
    return {
        "rule_id": finding.rule_id,
        "title": finding.title,
        "severity": finding.severity,
        "lowered_from": finding.lowered_from,
        "source": finding.source,
        "rule_source": finding.rule_source,
        "file": finding.file,
        "line": finding.line,
        "quote": finding.quote,
        "explanation": finding.explanation,
        "suggested_fix": (
            None
            if finding.suggested_fix is None
            else example_json(finding.suggested_fix)
        ),
    }


def report_json(report: Report) -> dict[str, object]:
    """Return the report as a JSON-ready dictionary."""
    return {
        "base": report.scope.base,
        "merge_base": report.scope.merge_base,
        "sources": sources_json(report.layers),
        "summary": {
            "files_checked": report.scope.files_checked,
            "files_with_rules": report.scope.files_with_rules,
            "rules_checked": report.scope.rules_checked,
            "findings": len(report.findings),
            **_severity_counts(report.findings),
            "by_rule": _rule_counts(report.findings),
            "allowed": len(report.allowed),
            "ignored_allow_comments": len(report.ignored_allows),
            "exceptions": len(report.layers.exceptions),
            "dropped": dict(report.dropped),
        },
        "findings": [finding_json(finding) for finding in report.findings],
        "allowed": [
            {
                "rule_id": item.rule_id,
                "file": item.file,
                "line": item.line,
                "reason": item.reason,
            }
            for item in report.allowed
        ],
        "ignored_allow_comments": [
            {"rule_id": item.rule_id, "file": item.file, "line": item.line}
            for item in report.ignored_allows
        ],
        "exceptions": exceptions_json(report.layers),
        "files_without_rules": list(report.scope.files_without_rules),
    }


def report_text(report: Report) -> list[str]:
    """Return the report as lines of text: findings grouped by file, then a summary."""
    lines: list[str] = []
    current = None
    for finding in report.findings:
        if finding.file != current:
            current = finding.file
            lines += ["", finding.file] if lines else [finding.file]
        lines += _finding_lines(finding, source_mark(finding, report.layers))
    lines += _allowed_lines(report)
    lines += recorded_lines(report.layers)
    lines += _ignored_lines(report)
    lines += _without_rules_lines(report.scope)
    if lines:
        lines.append("")
    lines.append(summary_line(report))
    lines += rule_sets_lines(report.layers)
    # Each section after the findings starts with a blank line; without
    # findings, the report must not start with one.
    return lines[1:] if lines[0] == "" else lines


def _finding_lines(finding: Finding, mark: str) -> list[str]:
    lines = [
        f"  {finding.line:>5}  {finding.severity:<6}  {finding.rule_id}  "
        f"{finding.title}{mark}",
        f"         {finding.quote}",
    ]
    if finding.explanation:
        lines.append(f"         {finding.explanation}")
    if finding.suggested_fix is not None:
        lines.append("         Suggested fix:")
        lines += [
            f"           {line}" if line.strip() else ""
            for line in finding.suggested_fix.code.split("\n")
        ]
    return lines


def _allowed_lines(report: Report) -> list[str]:
    if not report.allowed:
        return []
    lines = ["", "Allowed exceptions:"]
    lines += [
        f"  {item.file}:{item.line}  {item.rule_id}  {item.reason}"
        for item in report.allowed
    ]
    return lines


def _ignored_lines(report: Report) -> list[str]:
    if not report.ignored_allows:
        return []
    lines = ["", "Allow comments ignored because they give no reason:"]
    lines += [
        f"  {item.file}:{item.line}  {item.rule_id}" for item in report.ignored_allows
    ]
    lines.append(
        "  Write the reason after the rule ID: codetenet: allow <rule-id> <reason>"
    )
    return lines


def _without_rules_lines(scope: CheckScope) -> list[str]:
    files = scope.files_without_rules
    if not files:
        return []
    lines = ["", f"No rule was checked on {len(files)} changed file(s):"]
    lines += [f"  {path}" for path in files[:MAX_LISTED_FILES]]
    hidden = len(files) - MAX_LISTED_FILES
    if hidden > 0:
        lines.append(f"  and {hidden} more; the JSON report lists them all.")
    return lines


def summary_line(report: Report) -> str:
    """Return the one-line summary of the report."""
    counts = _severity_counts(report.findings)
    files = len({finding.file for finding in report.findings})
    if report.findings:
        result = (
            f"{len(report.findings)} finding(s) in {files} file(s): "
            f"{counts['must']} must, {counts['should']} should."
        )
    else:
        result = "No violations found."
    parts = [
        result,
        f"{report.scope.files_with_rules} of {report.scope.files_checked} changed "
        f"file(s) checked against {report.scope.rules_checked} rule(s).",
    ]
    if report.allowed:
        parts.append(f"{len(report.allowed)} allowed exception(s).")
    if report.ignored_allows:
        parts.append(f"{len(report.ignored_allows)} allow comment(s) ignored.")
    if report.dropped:
        dropped = ", ".join(f"{reason}: {n}" for reason, n in report.dropped.items())
        parts.append(f"Dropped AI findings ({dropped}).")
    return " ".join(parts)
