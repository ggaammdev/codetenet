"""Apply allowed exceptions (codetenet: allow comments).

A comment ``codetenet: allow <rule-id> <reason>`` silences that rule on the
comment's own line and on the line below it, so it can stand at the end of
the line it allows or on the line above. The text is matched wherever it
stands, so it works in every comment syntax (``#``, ``//``, ``/* */``,
``<!-- -->`` and others). A reason is required: an allow comment without one
is ignored, and the report lists it.

The report lists every allow comment in the change, whether or not a finding
was silenced by it, so the list is the same on every run: each allow comment
on a changed line or on the line above a changed line, for a rule that was
checked on that file.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.model import ChangedFile, Finding

_ALLOW_RE = re.compile(
    r"codetenet:\s*allow\s+"
    r"(?P<rule_id>[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*)(?![\w/-])"
    r"(?P<reason>.*?)"
    r"(?=codetenet:\s*allow\b|$)"
)
# A block comment's end, and any code after it, is not part of the reason.
_COMMENT_END_RE = re.compile(r"\s*(?:\*/|-->).*$")

CheckedFiles = Iterable[tuple[ChangedFile, Collection[str]]]
"""Each changed file with the IDs of the rules checked on it."""


@dataclass(frozen=True)
class AllowComment:
    """One ``codetenet: allow`` comment. ``reason`` is empty when none is given."""

    rule_id: str
    reason: str


@dataclass(frozen=True)
class AllowedException:
    """An allow comment with a reason, in the change.

    It is on ``line`` of ``file`` and silences ``rule_id`` on that line and
    on the line below.
    """

    rule_id: str
    file: str
    line: int
    reason: str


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
    ``allowed`` every allow comment with a reason in the change, and
    ``ignored`` every one without a reason, in file and line order.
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


def find_allow_comments(
    root: Path, files: CheckedFiles
) -> tuple[list[AllowedException], list[IgnoredAllow]]:
    """Return the allow comments in the change, with and without a reason.

    ``root`` is the repository root and ``files`` the changed files with the
    rules checked on each. An allow comment counts when it stands on a changed
    line or on the line above one, and names a rule checked on its file.
    """
    allowed: dict[AllowedException, None] = {}
    ignored: dict[IgnoredAllow, None] = {}
    for file, rule_ids in files:
        if not rule_ids:
            continue
        lines = read_lines(root / file.path)
        for number in _covering_lines(file, len(lines)):
            for comment in parse_allow_comments(lines[number - 1]):
                if comment.rule_id not in rule_ids:
                    continue
                if comment.reason:
                    item = AllowedException(
                        comment.rule_id, file.path, number, comment.reason
                    )
                    allowed[item] = None
                else:
                    ignored[IgnoredAllow(comment.rule_id, file.path, number)] = None
    return list(allowed), list(ignored)


def _covering_lines(file: ChangedFile, line_count: int) -> list[int]:
    """Return the lines whose allow comments can cover a changed line of ``file``:
    each changed line and the line above it."""
    numbers: set[int] = set()
    for first, last in file.changed_lines:
        numbers.update(range(max(1, first - 1), min(last, line_count) + 1))
    return sorted(numbers)


def apply_allowed_exceptions(
    root: Path, files: CheckedFiles, findings: Iterable[Finding]
) -> Suppression:
    """Silence the findings that an allow comment with a reason covers.

    ``root`` is the repository root, ``files`` the changed files with the
    rules checked on each, and ``findings`` the findings on their changed
    lines. Every allow comment in the change is returned, also those that
    silence no finding.
    """
    allowed, ignored = find_allow_comments(root, files)
    covered = {
        (item.rule_id, item.file, line)
        for item in allowed
        for line in (item.line, item.line + 1)
    }
    kept = tuple(
        finding
        for finding in findings
        if (finding.rule_id, finding.file, finding.line) not in covered
    )
    return Suppression(findings=kept, allowed=tuple(allowed), ignored=tuple(ignored))
