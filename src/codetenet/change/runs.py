"""Run folders: ``.codetenet/.runs/<run-id>/`` in the repository.

A run folder holds the files of one ``codetenet`` run, for example the AI
batches of a check. Run IDs are UTC timestamps with a random suffix, so they
sort by time and are unique. ``.codetenet/.runs/.gitignore`` contains ``*``,
so run folders are never committed. Only the newest ``KEEP_RUNS`` are kept.

``temporary_folder`` makes a folder such as ``.codetenet/.runs/sync-<run-id>/``
that is always removed afterwards, also after an error.
"""

import re
import secrets
import shutil
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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
    runs = _make_runs_dir(root)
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


@contextmanager
def temporary_folder(root: Path, prefix: str) -> Iterator[Path]:
    """Create ``.codetenet/.runs/<prefix>-<run-id>/`` and remove it afterwards.

    The folder is removed also when the block raises. When this created
    ``.codetenet/.runs/`` itself, that is removed too, so nothing is left behind.
    """
    runs = runs_dir(root)
    created = not runs.exists()
    folder = _make_runs_dir(root) / f"{prefix}-{new_run_id()}"
    folder.mkdir()
    try:
        yield folder
    finally:
        remove_tree(runs if created else folder)


def remove_tree(path: Path) -> None:
    """Delete the folder ``path`` and everything in it, if it exists.

    Read-only files are made writable first: on Windows, git makes the files
    under ``.git`` read-only, and they can't be deleted otherwise.
    """
    if path.exists():
        shutil.rmtree(path, onexc=_retry_writable)


def _retry_writable(
    function: Callable[[str], object], path: str, error: BaseException
) -> None:
    if not isinstance(error, PermissionError):
        raise error
    Path(path).chmod(stat.S_IWRITE)
    function(path)


def _make_runs_dir(root: Path) -> Path:
    """Create ``.codetenet/.runs/`` with its ``.gitignore`` when missing."""
    runs = runs_dir(root)
    runs.mkdir(parents=True, exist_ok=True)
    gitignore = runs / ".gitignore"
    if not gitignore.is_file():
        gitignore.write_text(GITIGNORE_TEXT, encoding="utf-8", newline="\n")
    return runs
