"""Apply allowed exceptions (codetenet: allow comments).

A comment ``codetenet: allow <rule-id> <reason>`` on the line of a finding or
on the line above it silences that rule for that line. The text is matched
wherever it stands, so it works in every comment syntax (``#``, ``//``,
``/* */``, ``<!-- -->`` and others). A reason is required: an allow comment
without one is ignored, and the report lists it.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.model import Finding

_ALLOW_RE = re.compile(
    r"codetenet:\s*allow\s+"
    r"(?P<rule_id>[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*)(?![\w/-])"
    r"(?P<reason>.*?)"
    r"(?=codetenet:\s*allow\b|$)"
)
# A block comment's end, and any code after it, is not part of the reason.
_COMMENT_END_RE = re.compile(r"\s*(?:\*/|-->).*$")


@dataclass(frozen=True)
class AllowComment:
    """One ``codetenet: allow`` comment. ``reason`` is empty when none is given."""

    rule_id: str
    reason: str


@dataclass(frozen=True)
class AllowedException:
    """A finding silenced by an allow comment on ``comment_line``."""

    finding: Finding
    reason: str
    comment_line: int


@dataclass(frozen=True)
class IgnoredAllow:
    """An allow comment without a reason, on ``line``, that was ignored."""

    rule_id: str
    file: str
    line: int


@dataclass(frozen=True)
class Suppression:
    """Findings after allowed exceptions.

    ``findings`` are the findings that remain, in their original order;
    ``allowed`` the silenced ones; ``ignored`` the allow comments without a
    reason that would otherwise have silenced a finding.
    """

    findings: tuple[Finding, ...]
    allowed: tuple[AllowedException, ...]
    ignored: tuple[IgnoredAllow, ...]


def parse_allow_comments(text: str) -> list[AllowComment]:
    """Return the allow comments in one line of code."""
    comments = []
    for match in _ALLOW_RE.finditer(text):
        reason = _COMMENT_END_RE.sub("", match["reason"]).strip()
        comments.append(AllowComment(rule_id=match["rule_id"], reason=reason))
    return comments


def apply_allowed_exceptions(root: Path, findings: Iterable[Finding]) -> Suppression:
    """Silence the findings that an allow comment with a reason covers.

    ``root`` is the repository root; each finding's file is read from it.
    """
    files: dict[str, list[str]] = {}
    kept: list[Finding] = []
    allowed: list[AllowedException] = []
    ignored: dict[IgnoredAllow, None] = {}
    for finding in findings:
        if finding.file not in files:
            files[finding.file] = read_lines(root / finding.file)
        exception, without_reason = _match(finding, files[finding.file])
        if exception is not None:
            allowed.append(exception)
            continue
        kept.append(finding)
        ignored.update(dict.fromkeys(without_reason))
    return Suppression(
        findings=tuple(kept), allowed=tuple(allowed), ignored=tuple(ignored)
    )


def _match(
    finding: Finding, lines: list[str]
) -> tuple[AllowedException | None, list[IgnoredAllow]]:
    """Return the allow comment that silences ``finding``, or the ignored ones."""
    without_reason = []
    for number in (finding.line, finding.line - 1):
        if not 1 <= number <= len(lines):
            continue
        for comment in parse_allow_comments(lines[number - 1]):
            if comment.rule_id != finding.rule_id:
                continue
            if comment.reason:
                return AllowedException(finding, comment.reason, number), []
            without_reason.append(IgnoredAllow(finding.rule_id, finding.file, number))
    return None, without_reason
