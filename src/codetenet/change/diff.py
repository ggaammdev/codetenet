"""Parse diffs into changed line ranges.

The input is ``git diff --unified=0`` output with ``a/`` and ``b/`` prefixes.
Only lines that exist in the new version of a file count as changed: a hunk
that only removes lines adds nothing. Deleted files, binary files and pure
renames have no added lines, so they don't appear in the result.
"""

import re

Ranges = tuple[tuple[int, int], ...]

_HUNK_RE = re.compile(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_ESCAPES = {
    "a": 0x07,
    "b": 0x08,
    "t": 0x09,
    "n": 0x0A,
    "v": 0x0B,
    "f": 0x0C,
    "r": 0x0D,
    '"': 0x22,
    "\\": 0x5C,
}


def parse_diff(text: str) -> dict[str, Ranges]:
    """Return the changed line ranges of each file in a zero-context diff.

    Keys are paths relative to the repository root with forward slashes, in
    the new version. Values are sorted, merged, inclusive 1-based ranges.
    """
    changes: dict[str, list[tuple[int, int]]] = {}
    path: str | None = None
    in_header = False
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            path, in_header = None, True
        elif in_header and line.startswith("+++ "):
            path = _new_path(line[4:])
        elif line.startswith("@@ "):
            in_header = False
            added = _hunk_range(line)
            if path is not None and added is not None:
                changes.setdefault(path, []).append(added)
    return {name: merge_ranges(ranges) for name, ranges in changes.items()}


def merge_ranges(ranges: list[tuple[int, int]]) -> Ranges:
    """Sort inclusive ranges and merge the ones that overlap or touch."""
    merged: list[tuple[int, int]] = []
    for first, last in sorted(ranges):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], last))
        else:
            merged.append((first, last))
    return tuple(merged)


def whole_file(line_count: int) -> Ranges:
    """Return the ranges of a file whose every line counts as changed."""
    return ((1, line_count),) if line_count > 0 else ()


def _hunk_range(line: str) -> tuple[int, int] | None:
    match = _HUNK_RE.match(line)
    if match is None:
        return None
    start = int(match.group(1))
    count = int(match.group(2)) if match.group(2) is not None else 1
    return (start, start + count - 1) if count > 0 else None


def _new_path(name: str) -> str | None:
    # git ends the name with a tab when it holds a space, for patch(1).
    name = name.removesuffix("\t")
    if name == "/dev/null":
        return None
    if name.startswith('"'):
        name = unquote(name)
    return name.removeprefix("b/")


def unquote(name: str) -> str:
    """Undo git's C-style quoting of a path such as ``"a/tab\\there.py"``."""
    body = name[1:-1] if len(name) >= 2 and name.endswith('"') else name[1:]
    out = bytearray()
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\" or index + 1 >= len(body):
            out += char.encode("utf-8")
            index += 1
            continue
        code = body[index + 1]
        if code in "01234567":
            out.append(int(body[index + 1 : index + 4], 8) & 0xFF)
            index += 4
        else:
            escaped = _ESCAPES.get(code)
            out += code.encode("utf-8") if escaped is None else bytes([escaped])
            index += 2
    return out.decode("utf-8", errors="replace")
