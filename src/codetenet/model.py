"""Data classes: CodeExample, Rule, ChangedFile, Change, Finding, BatchPart, Batch,
Source, RuleException."""

from dataclasses import dataclass
from pathlib import Path

SEVERITIES: tuple[str, ...] = ("must", "should")
"""Rule severities. A ``must`` violation makes a check fail."""

REPOSITORY_LAYER = "repository"
"""The layer name of a repository's own rules. No source may use it."""

EXCEPTION_ACTIONS: tuple[str, ...] = ("off", "should")
"""What a recorded exception does: switch a shared rule off, or lower it to
``should``."""

LANGUAGE_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "python": (".py",),
    "typescript": (".ts", ".tsx"),
    "javascript": (".js", ".jsx", ".mjs", ".cjs"),
    "java": (".java",),
}
"""Language IDs a rule's ``languages`` field may use, with their file extensions."""


@dataclass(frozen=True)
class CodeExample:
    """A fenced code block: its language tag and its code.

    ``language`` is the first word after the opening fence, for example
    ``python`` or ``ts``, or ``""`` when the block has none.
    """

    language: str
    code: str


@dataclass(frozen=True)
class Rule:
    """One coding rule, read from a rule file.

    ``dont_examples`` and ``do_examples`` are the code blocks of the
    ``## Don't`` and ``## Do`` sections, in order. ``source`` is the layer the
    rule comes from: a source's name, or ``REPOSITORY_LAYER`` for the
    repository's own rules. ``locked`` says whether its rule set's manifest
    locks it, so that no recorded exception can switch it off or lower it.
    """

    id: str
    title: str
    severity: str
    languages: tuple[str, ...]
    paths: tuple[str, ...]
    exclude: tuple[str, ...]
    pattern: str | None
    statement: str
    why: str
    dont_examples: tuple[CodeExample, ...]
    do_examples: tuple[CodeExample, ...]
    source_path: Path
    source: str = REPOSITORY_LAYER
    locked: bool = False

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
    the rule; regex findings have none. ``suggested_fix`` is the rule's Do
    example shown as the way to fix it. ``rule_source`` is the rule's layer: a
    source's name, or ``REPOSITORY_LAYER``. ``lowered_from`` is ``"must"``
    when a recorded ``should`` exception lowered the finding to ``should``,
    else ``None``.
    """

    rule_id: str
    title: str
    severity: str
    source: str
    file: str
    line: int
    quote: str
    explanation: str | None = None
    suggested_fix: CodeExample | None = None
    rule_source: str = REPOSITORY_LAYER
    lowered_from: str | None = None


@dataclass(frozen=True)
class BatchPart:
    """A changed file, or a part of it, and the AI rules to check it against.

    ``shown`` holds the sorted, inclusive ranges of 1-based line numbers the
    batch shows: the whole file, or its changed parts with context. ``whole``
    says which. ``line_count`` is the file's number of lines.
    """

    file: ChangedFile
    shown: tuple[tuple[int, int], ...]
    whole: bool
    line_count: int
    rules: tuple[Rule, ...]

    @property
    def code_lines(self) -> int:
        """The number of code lines the batch shows of this file."""
        return sum(last - first + 1 for first, last in self.shown)


@dataclass(frozen=True)
class Batch:
    """A group of changed files and AI rules for one AI answer.

    ``number`` counts from 1 and names the files: ``batch-001.md`` is answered
    in ``findings-001.json``.
    """

    number: int
    parts: tuple[BatchPart, ...]

    @property
    def batch_file(self) -> str:
        """The name of the batch file."""
        return f"batch-{self.number:03d}.md"

    @property
    def findings_file(self) -> str:
        """The name of the answer file the AI writes."""
        return f"findings-{self.number:03d}.json"

    @property
    def rules(self) -> tuple[Rule, ...]:
        """Every rule of the batch's parts, once each, sorted by ID."""
        unique = {rule.id: rule for part in self.parts for rule in part.rules}
        return tuple(unique[rule_id] for rule_id in sorted(unique))

    @property
    def code_lines(self) -> int:
        """The number of code lines the batch shows."""
        return sum(part.code_lines for part in self.parts)


@dataclass(frozen=True)
class Source:
    """A shared rule set named in ``.codetenet/config.toml``: one layer.

    ``git`` is the rules repository and ``folder`` the rule set's folder in
    it, both as the config writes them; ``folder`` is ``""`` for the root.
    ``paths`` holds globs that limit where the source's rules apply; empty
    means the whole repository.
    """

    name: str
    git: str
    folder: str = ""
    paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class RuleException:
    """A recorded exception to a shared rule, from ``.codetenet/config.toml``.

    ``action`` is a value of ``EXCEPTION_ACTIONS``. ``paths`` holds the globs
    of the files it covers; empty means the whole repository.
    """

    rule: str
    action: str
    reason: str
    paths: tuple[str, ...] = ()
