"""Run folders: ``.codetenet/.runs/<run-id>/`` in the repository.

A run folder holds the files of one ``codetenet`` run, for example the AI
batches of a check. Run IDs are UTC timestamps with a random suffix, so they
sort by time and are unique. ``.codetenet/.runs/.gitignore`` contains ``*``,
so run folders are never committed. Only the newest ``KEEP_RUNS`` are kept.
"""

import re
import secrets
import shutil
from datetime import UTC, datetime
from pathlib import Path

RUNS_PARTS = (".codetenet", ".runs")
KEEP_RUNS = 5
GITIGNORE_TEXT = "*\n"

_RUN_ID_RE = re.compile(r"\d{8}-\d{6}-\d{6}-[0-9a-f]{6}")


def new_run_id(now: datetime | None = None) -> str:
    """Return a new run ID such as ``20261214-104512-123456-a1b2c3`` (UTC)."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    return f"{moment:%Y%m%d-%H%M%S-%f}-{secrets.token_hex(3)}"


def is_run_id(name: str) -> bool:
    """Return whether ``name`` is a run ID."""
    return _RUN_ID_RE.fullmatch(name) is not None


def runs_dir(root: Path) -> Path:
    """Return the folder of the run folders in the repository at ``root``."""
    return root.joinpath(*RUNS_PARTS)


def create_run_dir(root: Path, now: datetime | None = None) -> Path:
    """Create a new run folder and remove all but the ``KEEP_RUNS`` newest.

    Also creates ``.codetenet/.runs/.gitignore`` when it is missing.
    """
    runs = runs_dir(root)
    runs.mkdir(parents=True, exist_ok=True)
    gitignore = runs / ".gitignore"
    if not gitignore.is_file():
        gitignore.write_text(GITIGNORE_TEXT, encoding="utf-8", newline="\n")
    run_dir = runs / new_run_id(now)
    run_dir.mkdir()
    prune_runs(runs, keep=KEEP_RUNS, current=run_dir)
    return run_dir


def prune_runs(runs: Path, keep: int = KEEP_RUNS, current: Path | None = None) -> None:
    """Remove all but the ``keep`` newest run folders in ``runs``.

    ``current`` is always kept and counts as one of them. Folders whose names
    are not run IDs are left alone.
    """
    others = sorted(
        path
        for path in runs.iterdir()
        if path.is_dir() and is_run_id(path.name) and path != current
    )
    keep_others = keep - 1 if current is not None else keep
    for path in others[: max(0, len(others) - keep_others)]:
        shutil.rmtree(path)
