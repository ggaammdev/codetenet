"""Group the changed files and their AI rules into batches within the limits.

A batch holds at most ``MAX_BATCH_LINES`` lines of code and at most
``MAX_BATCH_RULES`` rules. A file of up to ``WHOLE_FILE_MAX_LINES`` lines goes
in whole; a longer file goes in as its changed parts with ``CONTEXT_LINES``
lines of context on each side. A file with more than ``MAX_BATCH_RULES`` AI
rules has its rules split over several batches, and a file whose parts are
longer than ``MAX_BATCH_LINES`` has its parts split.

Files that share their AI rules go together: parts are ordered by language,
then by their rules, then by path, and packed in that order. A batch holds one
language, so each batch gives the model one coherent context.
"""

from collections.abc import Iterable, Mapping, Sequence

from codetenet.model import Batch, BatchPart, ChangedFile, Rule

MAX_BATCH_LINES = 800
"""The most lines of code one batch shows."""

MAX_BATCH_RULES = 12
"""The most rules one batch holds."""

WHOLE_FILE_MAX_LINES = 400
"""A file of up to this many lines goes into a batch whole."""

CONTEXT_LINES = 30
"""Lines of context on each side of a changed part of a longer file."""

Ranges = tuple[tuple[int, int], ...]


def shown_ranges(file: ChangedFile, line_count: int) -> tuple[Ranges, bool]:
    """Return the line ranges a batch shows of ``file``, and whether it is whole.

    ``line_count`` is the file's number of lines.
    """
    if line_count <= WHOLE_FILE_MAX_LINES:
        return ((1, line_count),) if line_count else (), True
    merged: list[tuple[int, int]] = []
    for first, last in file.changed_lines:
        if first > line_count:
            continue
        start = max(1, first - CONTEXT_LINES)
        end = min(line_count, last + CONTEXT_LINES)
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged), False


def split_ranges(ranges: Ranges, limit: int) -> list[Ranges]:
    """Split ``ranges`` into pieces of at most ``limit`` lines each.

    Ranges stay whole where they fit; a range longer than ``limit`` is cut.
    """
    pieces: list[Ranges] = []
    current: list[tuple[int, int]] = []
    size = 0
    for first, last in ranges:
        start = first
        while start <= last:
            length = last - start + 1
            if size + length <= limit:
                current.append((start, last))
                size += length
                break
            if not current:
                current.append((start, start + limit - 1))
                start += limit
            pieces.append(tuple(current))
            current, size = [], 0
    if current:
        pieces.append(tuple(current))
    return pieces


def file_parts(
    file: ChangedFile, rules: Sequence[Rule], line_count: int
) -> list[BatchPart]:
    """Return the batch parts of one file: its AI ``rules`` by its pieces."""
    ranges, whole = shown_ranges(file, line_count)
    chunks = [
        tuple(rules[start : start + MAX_BATCH_RULES])
        for start in range(0, len(rules), MAX_BATCH_RULES)
    ]
    return [
        BatchPart(
            file=file, shown=piece, whole=whole, line_count=line_count, rules=chunk
        )
        for chunk in chunks
        for piece in split_ranges(ranges, MAX_BATCH_LINES)
    ]


def plan_batches(
    files: Iterable[tuple[ChangedFile, Sequence[Rule]]],
    line_counts: Mapping[str, int],
) -> list[Batch]:
    """Group files and their AI rules into batches within the limits.

    ``files`` pairs each changed file with the AI rules that apply to it;
    files without AI rules get no batch. ``line_counts`` maps each file's
    path to its number of lines.
    """
    parts = [
        part
        for file, rules in files
        if rules
        for part in file_parts(file, rules, line_counts[file.path])
    ]
    parts.sort(key=_order)
    groups: list[list[BatchPart]] = []
    for part in parts:
        if groups and _fits(groups[-1], part):
            groups[-1].append(part)
        else:
            groups.append([part])
    return [
        Batch(number=number, parts=tuple(group))
        for number, group in enumerate(groups, start=1)
    ]


def _order(part: BatchPart) -> tuple[str, tuple[str, ...], str, int]:
    return (
        part.file.language or "",
        tuple(rule.id for rule in part.rules),
        part.file.path,
        part.shown[0][0] if part.shown else 0,
    )


def _fits(group: list[BatchPart], part: BatchPart) -> bool:
    if group[0].file.language != part.file.language:
        return False
    if sum(item.code_lines for item in group) + part.code_lines > MAX_BATCH_LINES:
        return False
    rule_ids = {rule.id for item in group for rule in item.rules}
    rule_ids.update(rule.id for rule in part.rules)
    return len(rule_ids) <= MAX_BATCH_RULES
