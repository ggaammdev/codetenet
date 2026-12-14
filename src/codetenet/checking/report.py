"""Merge findings and build the final report.

The same report serves ``codetenet check`` (regex findings only) and the
final report of ``codetenet verify`` (regex and verified AI findings). It is
shown as text, grouped by file, or as JSON with the same content.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from codetenet.checking.suppress import AllowedException, IgnoredAllow, Suppression
from codetenet.model import SEVERITIES, Finding


@dataclass(frozen=True)
class CheckScope:
    """What a check covered.

    ``base`` and ``merge_base`` describe the change (``None`` with
    ``--paths``). ``files_checked`` counts the changed files and
    ``rules_checked`` the rules that applied to at least one of them.
    """

    base: str | None
    merge_base: str | None
    files_checked: int
    rules_checked: int


@dataclass(frozen=True)
class Report:
    """The result of a check.

    ``findings`` are sorted, without duplicates and without the allowed
    exceptions. ``dropped`` counts AI findings the verification dropped, by
    reason.
    """

    scope: CheckScope
    findings: tuple[Finding, ...]
    allowed: tuple[AllowedException, ...] = ()
    ignored_allows: tuple[IgnoredAllow, ...] = ()
    dropped: Mapping[str, int] = field(default_factory=dict)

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
) -> Report:
    """Build a report from the findings left after allowed exceptions."""
    return Report(
        scope=scope,
        findings=sort_findings(suppression.findings),
        allowed=tuple(
            sorted(suppression.allowed, key=lambda item: _position(item.finding))
        ),
        ignored_allows=tuple(
            sorted(suppression.ignored, key=lambda item: (item.file, item.line))
        ),
        dropped=dict(dropped or {}),
    )


def _position(finding: Finding) -> tuple[str, int, str]:
    return finding.file, finding.line, finding.rule_id


def _severity_counts(findings: Iterable[Finding]) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def finding_json(finding: Finding) -> dict[str, object]:
    """Return a finding as it appears in the JSON report."""
    return {
        "rule_id": finding.rule_id,
        "title": finding.title,
        "severity": finding.severity,
        "source": finding.source,
        "file": finding.file,
        "line": finding.line,
        "quote": finding.quote,
        "explanation": finding.explanation,
    }


def report_json(report: Report) -> dict[str, object]:
    """Return the report as a JSON-ready dictionary."""
    return {
        "base": report.scope.base,
        "merge_base": report.scope.merge_base,
        "summary": {
            "files_checked": report.scope.files_checked,
            "rules_checked": report.scope.rules_checked,
            "findings": len(report.findings),
            **_severity_counts(report.findings),
            "allowed": len(report.allowed),
            "ignored_allow_comments": len(report.ignored_allows),
            "dropped": dict(report.dropped),
        },
        "findings": [finding_json(finding) for finding in report.findings],
        "allowed": [
            {
                **finding_json(item.finding),
                "reason": item.reason,
                "comment_line": item.comment_line,
            }
            for item in report.allowed
        ],
        "ignored_allow_comments": [
            {"rule_id": item.rule_id, "file": item.file, "line": item.line}
            for item in report.ignored_allows
        ],
    }


def report_text(report: Report) -> list[str]:
    """Return the report as lines of text: findings grouped by file, then a summary."""
    lines: list[str] = []
    current = None
    for finding in report.findings:
        if finding.file != current:
            current = finding.file
            lines += ["", finding.file] if lines else [finding.file]
        lines.append(
            f"  {finding.line:>5}  {finding.severity:<6}  {finding.rule_id}  "
            f"{finding.title}"
        )
        lines.append(f"         {finding.quote}")
        if finding.explanation:
            lines.append(f"         {finding.explanation}")
    lines += _allowed_lines(report)
    lines += _ignored_lines(report)
    if lines:
        lines.append("")
    lines.append(summary_line(report))
    return lines


def _allowed_lines(report: Report) -> list[str]:
    if not report.allowed:
        return []
    lines = ["", "Allowed exceptions:"]
    for item in report.allowed:
        finding = item.finding
        lines.append(
            f"  {finding.file}:{finding.line}  {finding.rule_id}  {item.reason}"
        )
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
        f"{report.scope.files_checked} file(s) checked against "
        f"{report.scope.rules_checked} rule(s).",
    ]
    if report.allowed:
        parts.append(f"{len(report.allowed)} allowed exception(s).")
    if report.ignored_allows:
        parts.append(f"{len(report.ignored_allows)} allow comment(s) ignored.")
    if report.dropped:
        dropped = ", ".join(f"{reason}: {n}" for reason, n in report.dropped.items())
        parts.append(f"Dropped AI findings ({dropped}).")
    return " ".join(parts)
