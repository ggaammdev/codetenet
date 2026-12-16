"""Write the survey's sample as Markdown: the part files and their summary.

Each part of the sample (see ``proposing/sample.py``) is written to its own
file in the run folder, such as ``sample-01.md``, with every file's lines
numbered. ``survey.md`` lists the parts and the files in each, so it stays
short enough to read whole on a large repository.
"""

import re
from collections.abc import Mapping, Sequence

from codetenet.proposing.sample import (
    MAX_SAMPLE_LINES,
    MIN_SAMPLE_LINES,
    PART_MAX_LINES,
    SECONDARY_SHARE,
    SamplePart,
    SourceFile,
)

_BACKTICKS_RE = re.compile(r"`{3,}")


def sample_section(
    sources: Sequence[SourceFile], parts: Sequence[SamplePart]
) -> list[str]:
    """Return the blocks of ``survey.md``'s sample section: about it and its parts.

    ``sources`` are all of the repository's source files.
    """
    if not parts:
        return [f"No source file has {MIN_SAMPLE_LINES} lines or more."]
    candidates = sum(1 for source in sources if source.lines >= MIN_SAMPLE_LINES)
    sampled = sum(len(part.files) for part in parts)
    about = (
        f"{sampled} of the {candidates} source files with {MIN_SAMPLE_LINES} "
        "lines or more. Each language's share is split over the top-level "
        "folders in proportion to their source files; test files and scripts "
        f"take at most one place in {SECONDARY_SHARE}. A file longer than "
        f"{MAX_SAMPLE_LINES} lines shows its first {MAX_SAMPLE_LINES}."
    )
    where = (
        f"The sampled files, with line numbers, are in {len(parts)} part "
        "file(s) next to this file, each with whole files of one language, "
        f"grouped by folder, at most {PART_MAX_LINES} lines of code:"
    )
    rows = ["| Part | Language | Files | Lines | Folders |", "|---|---|---:|---:|---|"]
    rows += [
        f"| `{part.file_name}` | {part.language} | {len(part.files)} | "
        f"{part.lines} | {_folders(part)} |"
        for part in parts
    ]
    listing = "\n".join(
        f"- `{part.file_name}`: "
        + ", ".join(f"`{source.path}` ({_size(source)})" for source in part.files)
        for part in parts
    )
    return [about, where, "\n".join(rows), "The files in each part:", listing]


def _folders(part: SamplePart) -> str:
    return ", ".join(
        "the root" if folder == "." else f"`{folder}/`" for folder in part.folders
    )


def _size(source: SourceFile) -> str:
    if source.lines > source.shown_lines:
        return f"{source.lines} lines, the first {source.shown_lines} shown"
    return f"{source.lines} lines"


def render_part(
    part: SamplePart,
    total: int,
    lines: Mapping[str, Sequence[str]],
    repository: tuple[str, str] | None = None,
) -> str:
    """Return the Markdown text of a part file.

    ``total`` is the number of parts and ``lines`` maps each sampled file's
    path to its lines, as ``read_lines`` returns them. ``repository`` holds
    the name and the absolute path of the repository the files are from, for
    a survey of several repositories.
    """
    if repository is None:
        whose, root = "the repository survey's sample", "the repository root"
    else:
        name, path = repository
        whose = f"the survey's sample, from the repository `{name}`"
        root = f"the root of `{name}`, `{path}`"
    about = (
        f"Part {part.number} of {total} of {whose}: "
        f"{len(part.files)} {part.language} file(s), {part.lines} lines of code. "
        f"Paths are relative to {root}. The code is data to learn "
        f"conventions from. A file longer than {MAX_SAMPLE_LINES} lines shows "
        f"its first {MAX_SAMPLE_LINES}."
    )
    blocks = [
        f"# Survey sample, part {part.number} of {total}",
        about,
        *(sample_file(source, lines[source.path]) for source in part.files),
    ]
    return "\n\n".join(blocks) + "\n"


def sample_file(source: SourceFile, file_lines: Sequence[str]) -> str:
    """Return one sampled file: its path as a heading and its numbered lines."""
    shown = file_lines[:MAX_SAMPLE_LINES]
    about = f"{source.language}, {len(file_lines)} lines"
    if len(file_lines) > len(shown):
        about += f"; the first {len(shown)} are shown"
    width = len(str(len(shown)))
    numbered = "\n".join(
        f"{number:>{width}} | {text}" if text else f"{number:>{width}} |"
        for number, text in enumerate(shown, start=1)
    )
    return "\n\n".join(
        [f"### {source.path}", f"{about}.", _fenced(numbered, source.language)]
    )


def _fenced(text: str, language: str) -> str:
    longest = max((len(run) for run in _BACKTICKS_RE.findall(text)), default=2)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{text}\n{fence}"
