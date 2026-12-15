"""Recorded exceptions and rule sets in a check's report.

A recorded exception (``[[exceptions]]`` in ``.codetenet/config.toml``)
affects a check when its rule would otherwise have been checked on a changed
file it covers. Rule selection (``rules/select.py``) has already taken the
rule of an ``off`` exception off the files it covers. A ``should`` exception
lowers its rule's ``must`` findings on the files it covers to ``should`` here,
for ``codetenet check`` and ``codetenet verify`` alike; where an ``off``
exception covers the same file, the rule isn't checked there, so ``off``
wins. Batch files don't change: a batch shows each rule as its file states
it.

``codetenet check`` checks regex rules only, so its report lists only the
exceptions for regex rules. ``codetenet prepare`` records the exceptions for
every rule in ``request.json``, with the sources, so that ``codetenet verify``
reports them without reading the config again.

The text report shows the rule set marks, the ``Recorded exceptions``
section and the ``Rule sets`` line only when the config has sources, so a
repository without them gets the same text as before.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from codetenet.model import REPOSITORY_LAYER, Finding, RuleException
from codetenet.rules.layers import Layers
from codetenet.rules.listing import exception_lines
from codetenet.rules.select import ExceptionScope, FileRules, Selection

RULE_KINDS: tuple[str, ...] = ("regex", "ai")


@dataclass(frozen=True)
class SourcePin:
    """A source as a check used it: its name, and the tag and commit it is
    pinned to in ``.codetenet/rules.lock``."""

    name: str
    tag: str
    commit: str


@dataclass(frozen=True)
class RecordedException:
    """A recorded exception that affected a check, with the changed files it
    covered there, in the change's order."""

    exception: RuleException
    files: tuple[str, ...]


@dataclass(frozen=True)
class LayerFacts:
    """The sources a check used, in the config's order, and the recorded
    exceptions that affected it, in the config's order. Both are empty when
    the config has no sources, and with ``--rules-dir``."""

    sources: tuple[SourcePin, ...] = ()
    exceptions: tuple[RecordedException, ...] = ()

    @property
    def shared(self) -> bool:
        """Whether the config has sources, so the text report shows them."""
        return bool(self.sources)


def layer_facts(
    layers: Layers | None, selection: Selection, kinds: Collection[str] = RULE_KINDS
) -> LayerFacts:
    """Return the sources of ``layers`` and the exceptions that affected the check.

    ``kinds`` are the kinds of rule the check checks: ``("regex",)`` for
    ``codetenet check``. ``layers`` is ``None`` with ``--rules-dir``.
    """
    if layers is None:
        return LayerFacts()
    return LayerFacts(
        sources=tuple(
            SourcePin(entry.name, entry.tag, entry.commit) for entry in layers.entries
        ),
        exceptions=recorded_exceptions(layers.exceptions, selection, kinds),
    )


def recorded_exceptions(
    exceptions: Iterable[RuleException],
    selection: Selection,
    kinds: Collection[str] = RULE_KINDS,
) -> tuple[RecordedException, ...]:
    """Return the exceptions whose rule, of one of ``kinds``, would otherwise
    have been checked on a changed file they cover, with those files."""
    recorded = []
    for exception in exceptions:
        scope = ExceptionScope(exception)
        files = tuple(
            file_rules.file.path
            for file_rules in selection.files
            if _affects(exception, file_rules, kinds)
            and scope.covers(file_rules.file.path)
        )
        if files:
            recorded.append(RecordedException(exception, files))
    return tuple(recorded)


def _affects(
    exception: RuleException, file_rules: FileRules, kinds: Collection[str]
) -> bool:
    """Whether the exception's rule was taken off the file (``off``) or is
    checked on it (``should``)."""
    rules = file_rules.off if exception.action == "off" else file_rules.rules
    return any(rule.id == exception.rule and rule.kind in kinds for rule in rules)


def lower_findings(
    findings: Iterable[Finding], exceptions: Iterable[RecordedException]
) -> list[Finding]:
    """Return ``findings`` with each ``must`` finding that a ``should``
    exception covers lowered to ``should``, with ``lowered_from`` set."""
    lowered = {
        (recorded.exception.rule, path)
        for recorded in exceptions
        if recorded.exception.action == "should"
        for path in recorded.files
    }
    return [
        replace(finding, severity="should", lowered_from=finding.severity)
        if finding.severity == "must" and (finding.rule_id, finding.file) in lowered
        else finding
        for finding in findings
    ]


def sources_json(facts: LayerFacts) -> list[dict[str, str]]:
    """Return the sources as reports and ``request.json`` hold them."""
    return [
        {"name": pin.name, "tag": pin.tag, "commit": pin.commit}
        for pin in facts.sources
    ]


def exceptions_json(facts: LayerFacts) -> list[dict[str, object]]:
    """Return the recorded exceptions as reports and ``request.json`` hold them."""
    return [
        {
            "rule_id": recorded.exception.rule,
            "action": recorded.exception.action,
            "reason": recorded.exception.reason,
            "paths": list(recorded.exception.paths),
            "files": list(recorded.files),
        }
        for recorded in facts.exceptions
    ]


def layer_facts_from_json(sources: object, exceptions: object) -> LayerFacts:
    """Read what ``sources_json`` and ``exceptions_json`` wrote.

    Raises ``KeyError``, ``TypeError`` or ``ValueError`` on another shape.
    """
    return LayerFacts(
        sources=tuple(
            SourcePin(str(item["name"]), str(item["tag"]), str(item["commit"]))
            for item in _items(sources)
        ),
        exceptions=tuple(_recorded(item) for item in _items(exceptions)),
    )


def _items(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, list) or not all(isinstance(i, dict) for i in value):
        raise TypeError("expected a list of objects")
    return value


def _recorded(item: Mapping[str, object]) -> RecordedException:
    return RecordedException(
        RuleException(
            rule=str(item["rule_id"]),
            action=str(item["action"]),
            reason=str(item["reason"]),
            paths=_texts(item["paths"]),
        ),
        files=_texts(item["files"]),
    )


def _texts(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise TypeError("expected a list of paths")
    return tuple(str(text) for text in value)


def source_mark(finding: Finding, facts: LayerFacts) -> str:
    """Return `` [<source>]`` for a shared rule's finding when the config has
    sources, else ``""``."""
    if not facts.shared or finding.rule_source == REPOSITORY_LAYER:
        return ""
    return f" [{finding.rule_source}]"


def recorded_lines(facts: LayerFacts) -> list[str]:
    """Return the text report's ``Recorded exceptions`` section, if any."""
    if not facts.exceptions:
        return []
    exceptions: Sequence[RuleException] = [
        recorded.exception for recorded in facts.exceptions
    ]
    return ["", *exception_lines(exceptions)]


def rule_sets_lines(facts: LayerFacts) -> list[str]:
    """Return the text report's last line, ``Rule sets: <name> <tag>, ...``,
    when the config has sources."""
    if not facts.shared:
        return []
    pins = ", ".join(f"{pin.name} {pin.tag}" for pin in facts.sources)
    return [f"Rule sets: {pins}."]
