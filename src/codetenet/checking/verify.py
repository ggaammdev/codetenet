"""Verify AI findings and build the final report.

This module is the only path for an AI finding into a report (architecture
rule 5). ``codetenet verify`` reads every batch's answer and keeps a finding
only when:

1. its rule and file were in that batch, and the rule was checked against
   the file part it points to;
2. its quote, with whitespace normalised, is found within ``QUOTE_WINDOW``
   lines of the stated line, on a line the batch showed. The line is then
   corrected to where the quote is; with several matches the nearest wins,
   the stated line first, then the line above before the line below. A quote
   of several lines must match as many consecutive lines, and its first
   line gives the finding's line. An empty quote is never found;
3. that line is a changed line.

The files are read again from the working tree, which is the truth. Every
other finding is dropped and counted by reason. The verified AI findings are
merged with the regex findings, duplicates removed (same rule, file and
line; the regex finding or the first answer wins), the recorded ``should``
exceptions that ``request.json`` lists lower their rules' ``must`` findings,
allowed exceptions are applied, and the report is written to ``report.json``
in the run folder. It lists the sources and the recorded exceptions that
``codetenet prepare`` recorded, so the config is not read again.
The report lists every allow comment in the change for a rule that applies
to its file, whether or not the AI reported a finding there, so the list
doesn't depend on the AI. Each verified AI finding gets its rule's Do example
as the suggested fix.
"""

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.checking.answers import (
    Answer,
    BatchFacts,
    RunFacts,
    load_answers,
    load_regex_findings,
    load_run,
)
from codetenet.checking.exceptions import lower_findings
from codetenet.checking.report import (
    CheckScope,
    Report,
    make_report,
    paths_without_rules,
    report_json,
    suggested_fix,
)
from codetenet.checking.suppress import apply_allowed_exceptions
from codetenet.model import Finding

REPORT_FILE = "report.json"
QUOTE_WINDOW = 3
"""An AI finding's quote must be within this many lines of the stated line."""

NOT_IN_BATCH = "rule or file not in batch"
QUOTE_NOT_FOUND = "quote not found"
NOT_CHANGED = "not a changed line"
DUPLICATE = "duplicate"
DROP_REASONS: tuple[str, ...] = (NOT_IN_BATCH, QUOTE_NOT_FOUND, NOT_CHANGED, DUPLICATE)
"""Why an AI finding is dropped, in the order the report lists them."""

_OFFSETS = tuple(
    offset
    for distance in range(QUOTE_WINDOW + 1)
    for offset in ((0,) if distance == 0 else (-distance, distance))
)


@dataclass
class _Verifier:
    """Checks answers against the run's facts and the files on disk."""

    run: RunFacts
    lines: dict[str, list[str]] = field(default_factory=dict)
    dropped: dict[str, int] = field(default_factory=dict)

    def file_lines(self, path: str) -> list[str]:
        if path not in self.lines:
            full = self.run.root / path
            self.lines[path] = read_lines(full) if full.is_file() else []
        return self.lines[path]

    def drop(self, reason: str) -> None:
        self.dropped[reason] = self.dropped.get(reason, 0) + 1

    def verify(self, batch: BatchFacts, answer: Answer) -> Finding | None:
        """Return the verified finding, or ``None`` after counting the drop."""
        file = _clean_path(answer.file)
        parts = [
            part
            for part in batch.parts
            if part.path == file and answer.rule_id in part.rules
        ]
        changed = self.run.files.get(file)
        rule = self.run.rules.get(answer.rule_id)
        if not parts or changed is None or rule is None:
            self.drop(NOT_IN_BATCH)
            return None
        shown = [lines for part in parts for lines in part.shown]
        line = find_quote(
            self.file_lines(file),
            answer.quote,
            answer.line,
            lambda number: _in_ranges(number, shown),
        )
        if line is None:
            self.drop(QUOTE_NOT_FOUND)
            return None
        if not changed.is_changed(line):
            self.drop(NOT_CHANGED)
            return None
        return Finding(
            rule_id=answer.rule_id,
            title=rule.title,
            severity=rule.severity,
            source="ai",
            file=file,
            line=line,
            quote=answer.quote.strip(),
            explanation=answer.explanation.strip() or None,
            suggested_fix=suggested_fix(rule.do_examples, changed.language),
            rule_source=rule.source,
        )


def normalise(text: str) -> str:
    """Return ``text`` with each run of whitespace made one space, and trimmed."""
    return " ".join(text.split())


def _quote_lines(quote: str) -> list[str]:
    lines = [normalise(line) for line in quote.splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def find_quote(
    lines: Sequence[str],
    quote: str,
    stated: int,
    allowed: Callable[[int], bool] = lambda number: True,
) -> int | None:
    """Return the line where ``quote`` is, nearest to ``stated``, or ``None``.

    ``lines`` are the file's lines and ``stated`` a 1-based line number. A
    match is a line within ``QUOTE_WINDOW`` of ``stated`` that ``allowed``
    accepts and whose normalised text contains the normalised quote. A quote
    of several lines must match as many consecutive lines.
    """
    wanted = _quote_lines(quote)
    if not wanted:
        return None
    for offset in _OFFSETS:
        start = stated + offset
        if allowed(start) and _matches_at(lines, start, wanted):
            return start
    return None


def _matches_at(lines: Sequence[str], start: int, wanted: list[str]) -> bool:
    if start < 1 or start + len(wanted) - 1 > len(lines):
        return False
    return all(
        part in normalise(lines[start - 1 + index]) for index, part in enumerate(wanted)
    )


def _in_ranges(number: int, ranges: Iterable[tuple[int, int]]) -> bool:
    return any(first <= number <= last for first, last in ranges)


def _clean_path(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./")


def verify_answers(run: RunFacts) -> tuple[list[Finding], dict[str, int]]:
    """Return the verified AI findings of every batch, and the drops by reason.

    Every batch's answer is read and validated first, so a missing or broken
    answer file stops verification before anything is reported.
    """
    answers = [(batch, load_answers(run, batch)) for batch in run.batches]
    verifier = _Verifier(run)
    findings = [
        finding
        for batch, batch_answers in answers
        for answer in batch_answers
        if (finding := verifier.verify(batch, answer)) is not None
    ]
    return findings, verifier.dropped


def merge_findings(
    regex: Iterable[Finding], ai: Iterable[Finding], dropped: dict[str, int]
) -> list[Finding]:
    """Return the regex findings, then the AI findings that duplicate none.

    Two findings are duplicates when they have the same rule, file and line.
    Each AI duplicate is counted in ``dropped``.
    """
    merged: dict[tuple[str, str, int], Finding] = {}
    for finding in regex:
        merged.setdefault((finding.rule_id, finding.file, finding.line), finding)
    for finding in ai:
        key = (finding.rule_id, finding.file, finding.line)
        if key in merged:
            dropped[DUPLICATE] = dropped.get(DUPLICATE, 0) + 1
        else:
            merged[key] = finding
    return list(merged.values())


def verify_run(run_dir: Path) -> Report:
    """Verify the AI answers in ``run_dir``, write ``report.json`` and return it."""
    run = load_run(run_dir)
    regex = load_regex_findings(run)
    ai, dropped = verify_answers(run)
    merged = lower_findings(merge_findings(regex, ai, dropped), run.layers.exceptions)
    checked = [(file, run.file_rules[path]) for path, file in run.files.items()]
    scope = CheckScope(
        base=run.base,
        merge_base=run.merge_base,
        files_checked=len(run.files),
        rules_checked=len(run.rules),
        files_without_rules=paths_without_rules(checked),
    )
    report = make_report(
        scope,
        apply_allowed_exceptions(run.root, checked, merged),
        {reason: dropped[reason] for reason in DROP_REASONS if dropped.get(reason)},
        run.layers,
    )
    text = json.dumps(report_json(report), indent=2, ensure_ascii=False) + "\n"
    (run_dir / REPORT_FILE).write_text(text, encoding="utf-8", newline="\n")
    return report
