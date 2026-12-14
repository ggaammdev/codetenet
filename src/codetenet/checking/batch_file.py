"""Write a batch as a plain Markdown file that any model can read and answer.

A batch file holds, in this order: short instructions; each rule in full;
each file with line numbers and a mark on the changed lines; and the answer
format with the name of the findings file to write.
"""

import re
from collections.abc import Mapping, Sequence

from codetenet.model import Batch, BatchPart, Rule

CHANGED_MARK = ">"
"""Marks a changed line in a batch file. Unmarked lines are context."""

ANSWER_EXAMPLE = """\
[
  {
    "rule_id": "arch/db-via-repository",
    "file": "services/orders-py/app/api/orders.py",
    "line": 42,
    "quote": "rows = db.execute(\\"SELECT * FROM orders\\")",
    "explanation": "The controller queries the database directly."
  }
]"""

_BACKTICKS_RE = re.compile(r"`{3,}")


def render_batch(batch: Batch, files: Mapping[str, Sequence[str]]) -> str:
    """Return the Markdown text of ``batch``.

    ``files`` maps each file's path to its lines, as ``read_lines`` returns them.
    """
    sections = [
        f"# CodeTenet batch {batch.number:03d}",
        *_instructions(batch),
        "## Rules",
        *(_rule_section(rule) for rule in batch.rules),
        "## Files",
        *(_file_section(part, files[part.file.path]) for part in batch.parts),
        *_answer_format(batch),
    ]
    return "\n\n".join(sections) + "\n"


def _instructions(batch: Batch) -> list[str]:
    rules = len(batch.rules)
    files = len(batch.parts)
    return [
        "## Instructions",
        f"Check a code change against {rules} coding rule(s) of this company. "
        f'The change touches the {files} file part(s) under "Files".',
        "\n".join(
            [
                "- Check each file only against the rules listed for it.",
                f"- Report only violations on changed lines: the lines marked "
                f"`{CHANGED_MARK}` before the line number. Unmarked lines are "
                "context; read them, but don't report them. For example, in "
                f"`{CHANGED_MARK}   12 | total = 0` line 12 is changed and its code "
                "is `total = 0`.",
                "- Quote the code exactly: one line of code, copied verbatim from "
                "the file, without the line number or the change mark.",
                "- Report a violation only when the rule's statement, reason and "
                "examples clearly cover it. When unsure, don't report.",
                "- An empty list `[]` is a good answer when nothing breaks a rule.",
                f"- Write your answer to `{batch.findings_file}` in the same folder "
                'as this file, in the format under "Answer format". Write the '
                "file even when the list is empty.",
            ]
        ),
    ]


def _rule_section(rule: Rule) -> str:
    parts = [
        f"### {rule.id}",
        f"- Title: {rule.title}\n- Severity: {rule.severity}",
        rule.statement,
        f"#### Why\n\n{rule.why}",
        "#### Don't",
        *(_fenced(example.code, "") for example in rule.dont_examples),
        "#### Do",
        *(_fenced(example.code, "") for example in rule.do_examples),
    ]
    return "\n\n".join(parts)


def _file_section(part: BatchPart, lines: Sequence[str]) -> str:
    rule_ids = ", ".join(f"`{rule.id}`" for rule in part.rules)
    if part.whole:
        shows = f"The whole file, {part.line_count} line(s)."
    else:
        shows = (
            f"Changed parts of a {part.line_count}-line file, with context. "
            "Lines not shown are unchanged."
        )
    header = [
        f"### {part.file.path}",
        f"- Rules for this file: {rule_ids}\n"
        f"- Changed lines: {_ranges_text(_changed_shown(part))}\n- {shows}",
    ]
    width = len(str(part.shown[-1][1])) if part.shown else 1
    blocks = []
    for first, last in part.shown:
        numbered = [
            _numbered_line(part, number, lines[number - 1], width)
            for number in range(first, last + 1)
        ]
        label = "" if part.whole else f"Lines {first}-{last}:\n\n"
        blocks.append(label + _fenced("\n".join(numbered), part.file.language or ""))
    return "\n\n".join([*header, *blocks])


def _numbered_line(part: BatchPart, number: int, text: str, width: int) -> str:
    mark = CHANGED_MARK if part.file.is_changed(number) else " "
    prefix = f"{mark} {number:>{width}} |"
    return f"{prefix} {text}" if text else prefix


def _changed_shown(part: BatchPart) -> list[tuple[int, int]]:
    return [
        (max(first, start), min(last, end))
        for first, last in part.file.changed_lines
        for start, end in part.shown
        if first <= end and start <= last
    ]


def _ranges_text(ranges: Sequence[tuple[int, int]]) -> str:
    return ", ".join(
        str(first) if first == last else f"{first}-{last}" for first, last in ranges
    )


def _fenced(text: str, language: str) -> str:
    longest = max((len(run) for run in _BACKTICKS_RE.findall(text)), default=2)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{text}\n{fence}"


def _answer_format(batch: Batch) -> list[str]:
    return [
        "## Answer format",
        f"Write `{batch.findings_file}`: a JSON list with one object per "
        "violation, or `[]` when there is none. This example only shows the "
        "format; it is not about the files above.",
        _fenced(ANSWER_EXAMPLE, "json"),
        "\n".join(
            [
                "- `rule_id`: a rule listed for that file.",
                "- `file`: the file's path, as in its heading above.",
                "- `line`: the number of the line you quote.",
                "- `quote`: that one line of code, copied exactly, without the "
                "line number or the change mark.",
                "- `explanation`: one sentence on how the line breaks the rule.",
            ]
        ),
    ]
