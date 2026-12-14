"""Choose the sample of source files a survey shows, and split it into parts.

The sample holds at most ``MAX_SAMPLE_FILES`` files, spread over languages and
folders, and is chosen without randomness: the same repository always gives
the same sample.

- Files under ``MIN_SAMPLE_LINES`` lines are left out; they show little.
- Each language gets a share in proportion to its files, and at least
  ``MIN_PER_LANGUAGE`` when it has that many.
- Within a language, test files and command-line scripts (files in a
  ``SCRIPT_FOLDERS`` folder) together take at most one place in
  ``SECONDARY_SHARE``, so that they don't crowd out the code the rules are
  mostly about.
- The places of the code, and those of the tests and scripts, are split over
  the top-level folders in proportion to their files, so a big main package
  gets most of the sample. Within a top-level folder, files are taken in turn
  from each folder at every level of the tree, larger folders first, and the
  largest files of a folder first.

The sample is then split into parts of whole files, one language each,
grouped by folder and at most ``PART_MAX_LINES`` lines shown, so each part can
be read on its own.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from pathlib import PurePosixPath

MAX_SAMPLE_FILES = 30
MAX_SAMPLE_LINES = 300
"""A sampled file longer than this shows only its first lines."""
MIN_SAMPLE_LINES = 10
MIN_PER_LANGUAGE = 3
SECONDARY_SHARE = 5
"""Test files and scripts take at most one place in this many of a language."""
PART_MAX_LINES = 1500
"""A part of the sample shows at most this many lines of code."""
PART_FILE = "sample-{number:02d}.md"

TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "spec", "specs", "testing"})
SCRIPT_FOLDERS = frozenset({"scripts", "script", "bin"})
"""Folders, at any level, whose files are treated as command-line scripts."""
_TEST_NAME_RE = re.compile(
    r"^test_.*\.py$|_test\.py$|^conftest\.py$"
    r"|\.(test|spec)\.[cm]?[jt]sx?$"
    r"|(Test|Tests|IT)\.java$"
)
_ROOT_AREA = ""


@dataclass(frozen=True)
class SourceFile:
    """A source file in a supported language, with its number of lines."""

    path: str
    """Relative to the repository root, with forward slashes."""
    language: str
    lines: int

    @property
    def shown_lines(self) -> int:
        """The number of lines the sample shows of this file."""
        return min(self.lines, MAX_SAMPLE_LINES)

    @property
    def folder(self) -> str:
        """The folder that holds the file, ``.`` for the repository root."""
        return PurePosixPath(self.path).parent.as_posix()


@dataclass(frozen=True)
class SamplePart:
    """A part of the sample: whole files of one language, in folder order."""

    number: int
    language: str
    files: tuple[SourceFile, ...]

    @property
    def file_name(self) -> str:
        """The part's file name in the run folder, such as ``sample-01.md``."""
        return PART_FILE.format(number=self.number)

    @property
    def lines(self) -> int:
        """The number of code lines the part shows."""
        return _shown(self.files)

    @property
    def folders(self) -> tuple[str, ...]:
        """The folders of the part's files, in order, each once."""
        return tuple(dict.fromkeys(source.folder for source in self.files))


def is_test_file(path: str) -> bool:
    """Return whether ``path`` looks like a test file, by its folders or name."""
    pure = PurePosixPath(path)
    in_test_folder = any(part.lower() in TEST_FOLDERS for part in pure.parts[:-1])
    return in_test_folder or _TEST_NAME_RE.search(pure.name) is not None


def is_script_file(path: str) -> bool:
    """Return whether ``path`` is in a folder of command-line scripts."""
    return any(
        part.lower() in SCRIPT_FOLDERS for part in PurePosixPath(path).parts[:-1]
    )


def choose_sample(sources: Sequence[SourceFile]) -> list[SourceFile]:
    """Return the sample, sorted by language and path."""
    by_language: dict[str, list[SourceFile]] = {}
    for source in sorted(sources, key=lambda source: source.path):
        if source.lines >= MIN_SAMPLE_LINES:
            by_language.setdefault(source.language, []).append(source)
    quotas = language_quotas({lang: len(files) for lang, files in by_language.items()})
    chosen = [
        source
        for language, files in by_language.items()
        for source in _language_sample(files, quotas[language])
    ]
    return sorted(chosen, key=lambda source: (source.language, source.path))


def language_quotas(counts: Mapping[str, int]) -> dict[str, int]:
    """Return how many files to sample per language, ``MAX_SAMPLE_FILES`` in all.

    Each language first gets up to ``MIN_PER_LANGUAGE``; the remaining places
    go one at a time to the language with the most files per place it already
    has (ties go to the first language by name).
    """
    quotas = {
        language: min(count, MIN_PER_LANGUAGE) for language, count in counts.items()
    }
    for _ in range(MAX_SAMPLE_FILES - sum(quotas.values())):
        open_languages = [
            lang for lang in sorted(counts) if quotas[lang] < counts[lang]
        ]
        if not open_languages:
            break
        best = max(open_languages, key=lambda lang: counts[lang] / (quotas[lang] + 1))
        quotas[best] += 1
    return quotas


def _language_sample(files: Sequence[SourceFile], quota: int) -> list[SourceFile]:
    secondary = [source for source in files if _is_secondary(source.path)]
    code = [source for source in files if not _is_secondary(source.path)]
    secondary_places = min(len(secondary), quota // SECONDARY_SHARE)
    code_places = min(len(code), quota - secondary_places)
    secondary_places = min(len(secondary), quota - code_places)
    return weighted_pick(code, code_places) + weighted_pick(secondary, secondary_places)


def _is_secondary(path: str) -> bool:
    return is_test_file(path) or is_script_file(path)


def weighted_pick(files: Sequence[SourceFile], places: int) -> list[SourceFile]:
    """Return ``places`` of ``files``, split over the top-level folders by size.

    Each top-level folder (and the files at the root, together) gets places
    in proportion to its number of files; within it, files come in
    ``spread_order``.
    """
    areas: dict[str, list[SourceFile]] = {}
    for source in files:
        parts = source.path.split("/")
        areas.setdefault(parts[0] if len(parts) > 1 else _ROOT_AREA, []).append(source)
    shares = share_places({area: len(group) for area, group in areas.items()}, places)
    return [
        source
        for area in sorted(areas)
        for source in spread_order(areas[area])[: shares[area]]
    ]


def share_places(sizes: Mapping[str, int], places: int) -> dict[str, int]:
    """Split ``places`` over groups in proportion to their ``sizes``.

    Each group gets the whole part of its proportional share; the places left
    go to the largest remainders (ties: the larger group, then the first by
    name). No group gets more places than its size.
    """
    total = sum(sizes.values())
    places = min(places, total)
    if places <= 0:
        return dict.fromkeys(sizes, 0)
    shares = {name: size * places // total for name, size in sizes.items()}
    by_remainder = sorted(
        sizes, key=lambda name: (-(sizes[name] * places % total), -sizes[name], name)
    )
    for name in by_remainder[: places - sum(shares.values())]:
        shares[name] += 1
    return shares


def spread_order(files: Sequence[SourceFile]) -> list[SourceFile]:
    """Return ``files`` in an order where every beginning is spread over folders.

    At each level the folder's own files form one group and each subfolder
    another; the groups take turns, the group with the most files first. A
    folder's own files come largest first (up to ``MAX_SAMPLE_LINES``).
    """
    return _spread(files, depth=0)


def _spread(files: Sequence[SourceFile], depth: int) -> list[SourceFile]:
    own = [source for source in files if source.path.count("/") == depth]
    subfolders: dict[str, list[SourceFile]] = {}
    for source in files:
        parts = source.path.split("/")
        if len(parts) > depth + 1:
            subfolders.setdefault(parts[depth], []).append(source)
    groups = [_spread(group, depth + 1) for group in subfolders.values()]
    if own:
        groups.append(sorted(own, key=_size_key))
    groups.sort(key=lambda group: (-len(group), group[0].path))
    longest = max((len(group) for group in groups), default=0)
    return [
        group[turn] for turn in range(longest) for group in groups if turn < len(group)
    ]


def _size_key(source: SourceFile) -> tuple[int, str]:
    return (-source.shown_lines, source.path)


def plan_parts(sample: Iterable[SourceFile]) -> list[SamplePart]:
    """Split the sample into parts of whole files.

    Files are ordered by language, folder and path, and fill the parts in
    turn. A part holds one language and at most ``PART_MAX_LINES`` shown
    lines, so a folder is split over two parts only where a part is full.
    """
    ordered = sorted(
        sample,
        key=lambda source: (source.language, source.folder.split("/"), source.path),
    )
    groups: list[list[SourceFile]] = []
    for _language, by_language in groupby(ordered, key=lambda s: s.language):
        current: list[SourceFile] = []
        for source in by_language:
            if current and _shown(current) + source.shown_lines > PART_MAX_LINES:
                groups.append(current)
                current = []
            current.append(source)
        groups.append(current)
    return [
        SamplePart(number=number, language=files[0].language, files=tuple(files))
        for number, files in enumerate(groups, start=1)
    ]


def _shown(files: Iterable[SourceFile]) -> int:
    return sum(source.shown_lines for source in files)
