"""Fail when a module under src/codetenet/ has more than 400 lines."""

import sys
from pathlib import Path

MAX_LINES = 400
SOURCE_DIR = Path(__file__).resolve().parent.parent / "src" / "codetenet"


def main() -> int:
    """Print every module over the limit and return 1 if there is one."""
    too_long = []
    for path in sorted(SOURCE_DIR.rglob("*.py")):
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > MAX_LINES:
            too_long.append((path, lines))
    for path, lines in too_long:
        relative = path.relative_to(SOURCE_DIR.parent.parent).as_posix()
        print(f"{relative}: {lines} lines (limit {MAX_LINES})")
    if too_long:
        return 1
    print(f"All modules have at most {MAX_LINES} lines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
