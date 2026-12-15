"""What ``codetenet rules sync`` did, and the text and JSON it prints.

The text has one line per source, for example
``company: v2.3.0 to v2.4.0, 213 rules (4 locked)`` or
``billing-team: v1.1.0, unchanged``, then one line per removed source. The
JSON is the lock's content with ``changed`` for each source, plus the names of
the removed sources.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from codetenet.errors import CodeTenetError
from codetenet.rules.sources import CONFIG_FILE, SYNC_COMMAND, LockEntry, lock_json

NO_SOURCES = f"No [[sources]] in {CONFIG_FILE}, so there are no rule sets to sync."


@dataclass(frozen=True)
class SourceResult:
    """What sync did with one source."""

    entry: LockEntry
    """The source's entry in the lock as written."""
    previous: LockEntry | None
    """The lock's entry with the same name before the sync, if any."""
    fetched: bool
    rules: int
    locked: int


@dataclass(frozen=True)
class SyncResult:
    """What sync did."""

    sources: tuple[SourceResult, ...]
    """One per source of the config, in its order."""
    removed: tuple[str, ...]
    """Lock entries and folders under ``.codetenet/shared/`` that were removed."""


def sync_lines(result: SyncResult) -> list[str]:
    """Return the text output: one line per source."""
    lines = [_source_line(item) for item in result.sources]
    lines += [f"{name}: removed" for name in result.removed]
    return lines if result.sources else [*lines, NO_SOURCES]


def sync_json(result: SyncResult) -> dict[str, Any]:
    """Return the JSON output: the lock's content, ``changed`` for each source,
    and the names of the removed sources."""
    data = lock_json(item.entry for item in result.sources)
    for item, source in zip(result.sources, data["sources"], strict=True):
        source["changed"] = item.fetched
    data["removed"] = list(result.removed)
    return data


def sync_failure(problems: Sequence[str]) -> CodeTenetError:
    """Return the error that lists every problem sync found."""
    listed = "\n".join(problems)
    return CodeTenetError(
        f"rules sync found {len(problems)} problem(s), so it changed nothing:\n"
        f"{listed}\nFix them, then run {SYNC_COMMAND} again. A problem in a rule "
        "set's files is fixed in its rules repository; until then, --pin "
        "NAME=TAG keeps a source at a tag that works."
    )


def _source_line(item: SourceResult) -> str:
    entry, previous = item.entry, item.previous
    if not item.fetched:
        return f"{entry.name}: {entry.tag}, unchanged"
    counts = f"{item.rules} rule{'' if item.rules == 1 else 's'}"
    counts += f" ({item.locked} locked)" if item.locked else ""
    if previous is not None and previous.tag != entry.tag:
        return f"{entry.name}: {previous.tag} to {entry.tag}, {counts}"
    same = previous is not None and (previous.git, previous.folder) == (
        entry.git,
        entry.folder,
    )
    restored = ", copy restored" if same else ""
    return f"{entry.name}: {entry.tag}{restored}, {counts}"
