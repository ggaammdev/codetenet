"""Choose the sample of source files a survey shows.

The sample holds at most ``MAX_SAMPLE_FILES`` files, spread over languages and
folders, and is chosen without randomness: the same repository always gives
the same sample.

- Files under ``MIN_SAMPLE_LINES`` lines are left out; they show little.
- Each language gets a share in proportion to its files, and at least
  ``MIN_PER_LANGUAGE`` when it has that many.
- Within a language, at most one file in ``TEST_SHARE`` is a test file, so
  that tests don't crowd out the code the rules are mostly about.
- Within a language, files are taken in turn from each folder at every level
  of the tree, larger folders first, and the largest files of a folder first.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

MAX_SAMPLE_FILES = 30
MAX_SAMPLE_LINES = 300
"""A sampled file longer than this shows only its first lines."""
MIN_SAMPLE_LINES = 10
MIN_PER_LANGUAGE = 3
TEST_SHARE = 5

TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "spec", "specs", "testing"})
_TEST_NAME_RE = re.compile(
    r"^test_.*\.py$|_test\.py$|^conftest\.py$"
    r"|\.(test|spec)\.[cm]?[jt]sx?$"
    r"|(Test|Tests|IT)\.java$"
)


@dataclass(frozen=True)
class SourceFile:
    """A source file in a supported language, with its number of lines."""

    path: str
    """Relative to the repository root, with forward slashes."""
    language: str
    lines: int


def is_test_file(path: str) -> bool:
    """Return whether ``path`` looks like a test file, by its folders or name."""
    pure = PurePosixPath(path)
    in_test_folder = any(part.lower() in TEST_FOLDERS for part in pure.parts[:-1])
    return in_test_folder or _TEST_NAME_RE.search(pure.name) is not None


def choose_sample(sources: Sequence[SourceFile]) -> list[SourceFile]:
    """Return the sample, sorted by language and path."""
    by_language: dict[str, list[SourceFile]] = {}
    for source in sources:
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
    tests = [source for source in files if is_test_file(source.path)]
    code = [source for source in files if not is_test_file(source.path)]
    test_places = min(len(tests), quota // TEST_SHARE)
    code_places = min(len(code), quota - test_places)
    test_places = min(len(tests), quota - code_places)
    return spread_order(code)[:code_places] + spread_order(tests)[:test_places]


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
    return (-min(source.lines, MAX_SAMPLE_LINES), source.path)
