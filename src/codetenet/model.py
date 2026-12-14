"""Data classes: Rule, ChangedFile, Change, Finding."""

from dataclasses import dataclass
from pathlib import Path

SEVERITIES: tuple[str, ...] = ("must", "should")
"""Rule severities. A ``must`` violation makes a check fail."""

LANGUAGE_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "python": (".py",),
    "typescript": (".ts", ".tsx"),
    "javascript": (".js", ".jsx", ".mjs", ".cjs"),
    "java": (".java",),
}
"""Language IDs a rule's ``languages`` field may use, with their file extensions."""


@dataclass(frozen=True)
class Rule:
    """One coding rule, read from a rule file."""

    id: str
    title: str
    severity: str
    languages: tuple[str, ...]
    paths: tuple[str, ...]
    exclude: tuple[str, ...]
    pattern: str | None
    statement: str
    why: str
    dont_examples: tuple[str, ...]
    do_examples: tuple[str, ...]
    source_path: Path

    @property
    def kind(self) -> str:
        """``regex`` for a rule with a pattern, ``ai`` for one without."""
        return "regex" if self.pattern is not None else "ai"


@dataclass(frozen=True)
class ChangedFile:
    """A text file in the change, with the lines the developer changed.

    ``path`` is relative to the repository root, with forward slashes.
    ``language`` is a key of ``LANGUAGE_EXTENSIONS``, or ``None`` for other text
    files. ``changed_lines`` holds sorted, non-overlapping, inclusive ranges of
    1-based line numbers in the file as it is now.
    """

    path: str
    language: str | None
    changed_lines: tuple[tuple[int, int], ...]

    def is_changed(self, line: int) -> bool:
        """Return whether ``line`` (1-based) is a changed line."""
        return any(first <= line <= last for first, last in self.changed_lines)


@dataclass(frozen=True)
class Change:
    """The developer's change: the files and lines to check.

    ``base`` is the base reference and ``merge_base`` the commit the change is
    compared with; both are ``None`` with ``--paths``, where every line counts
    as changed.
    """

    root: Path
    base: str | None
    merge_base: str | None
    files: tuple[ChangedFile, ...]


FINDING_SOURCES: tuple[str, ...] = ("regex", "ai")
"""Where a finding comes from: a regex rule's pattern, or the AI's judgement."""


@dataclass(frozen=True)
class Finding:
    """A rule violation on one line of a changed file.

    ``file`` is relative to the repository root, with forward slashes, and
    ``line`` is 1-based. ``quote`` is the code on that line (for a regex
    finding, the whole line without surrounding whitespace). ``source`` is a
    value of ``FINDING_SOURCES``. ``explanation`` says why the line breaks
    the rule; regex findings have none.
    """

    rule_id: str
    title: str
    severity: str
    source: str
    file: str
    line: int
    quote: str
    explanation: str | None = None
