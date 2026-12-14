"""Data classes: Rule, ChangedFile, Finding, Batch."""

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
