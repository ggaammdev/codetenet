"""Where the shared rule sets are pinned and copied in a code repository.

``codetenet rules sync`` copies each source's rule set to
``.codetenet/shared/<name>/`` and records the source in
``.codetenet/rules.lock``: JSON with a two-space indent, the sources in the
config's order and a final newline. Each entry holds the source's ``name``,
``git`` and ``folder`` as the config writes them (``folder`` is ``""`` for the
root), the ``tag`` and ``commit`` it is pinned to, and ``files`` and ``hash``
of its copy.

A copy's hash is the SHA-256 over every file under the copy's folder, in the
order of their paths relative to it, with forward slashes. For each file: the
path as UTF-8, a zero byte, the file's bytes with every CRLF turned into LF,
and a zero byte. ``files`` is the number of those files. A Windows checkout
with CRLF line endings therefore has the same hash.

``compare_sources`` compares the config's sources, the lock and the copies,
without running git.
"""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from codetenet.change.config import CONFIG_PARTS
from codetenet.errors import CodeTenetError
from codetenet.model import Source
from codetenet.rules.lint import Problem
from codetenet.rules.ruleset import version_key

LOCK_PARTS = (".codetenet", "rules.lock")
SHARED_PARTS = (".codetenet", "shared")
LOCK_VERSION = 1
LOCK_FIELDS = ("name", "git", "folder", "tag", "commit", "files", "hash")
CONFIG_FILE = "/".join(CONFIG_PARTS)
SYNC_COMMAND = "codetenet rules sync"

_LOCK_FILE = "/".join(LOCK_PARTS)
_SHARED_FOLDER = "/".join(SHARED_PARTS)


@dataclass(frozen=True)
class LockEntry:
    """A source as ``.codetenet/rules.lock`` records it."""

    name: str
    git: str
    folder: str
    tag: str
    commit: str
    files: int
    hash: str

    def same_source(self, source: Source) -> bool:
        """Whether the entry has the source's ``name``, ``git`` and ``folder``."""
        return (self.name, self.git, self.folder) == (
            source.name,
            source.git,
            source.folder,
        )


@dataclass(frozen=True)
class CopyHash:
    """The number of files in a copy and their hash, ``sha256:<hex>``."""

    files: int
    hash: str


@dataclass(frozen=True)
class SourceState:
    """A source of the config, with its lock entry and its copy."""

    source: Source
    entry: LockEntry | None
    """The lock entry with the source's name, whatever its ``git`` and ``folder``."""
    copy: CopyHash | None
    """The copy's files and hash, or ``None`` when its folder is missing."""

    @property
    def pinned(self) -> bool:
        """Whether the lock has an entry with the same name, git and folder."""
        return self.entry is not None and self.entry.same_source(self.source)

    @property
    def in_sync(self) -> bool:
        """Whether the source is pinned and its copy matches the lock."""
        return (
            self.pinned
            and self.copy is not None
            and self.entry is not None
            and (self.copy.files, self.copy.hash) == (self.entry.files, self.entry.hash)
        )


@dataclass(frozen=True)
class Comparison:
    """The config's sources compared with the lock and the copies."""

    sources: tuple[SourceState, ...]
    """One state per source, in the config's order."""
    entries: tuple[LockEntry, ...]
    """The lock's entries as they are."""
    extra_entries: tuple[str, ...]
    """Names of lock entries that no source of the config has."""
    extra_folders: tuple[str, ...]
    """Names of what ``.codetenet/shared/`` holds that no source of the config has."""

    @property
    def agrees(self) -> bool:
        """Whether every source is in sync and nothing else is there."""
        return (
            all(state.in_sync for state in self.sources)
            and not self.extra_entries
            and not self.extra_folders
        )

    def problems(self) -> list[Problem]:
        """Return a problem for each disagreement, each saying to run sync."""
        problems = [problem for s in self.sources for problem in _state_problems(s)]
        problems += [
            Problem(
                _LOCK_FILE,
                f'the entry "{name}" belongs to no source of {CONFIG_FILE}. '
                f"Run {SYNC_COMMAND} to remove it.",
            )
            for name in self.extra_entries
        ]
        problems += [
            Problem(
                f"{_SHARED_FOLDER}/{name}",
                f"belongs to no source of {CONFIG_FILE}. Run {SYNC_COMMAND} to "
                "remove it.",
            )
            for name in self.extra_folders
        ]
        return problems


def lock_path(root: Path) -> Path:
    """Return the lock file of the repository at ``root``."""
    return root.joinpath(*LOCK_PARTS)


def shared_dir(root: Path) -> Path:
    """Return the folder of the copies, ``.codetenet/shared/``."""
    return root.joinpath(*SHARED_PARTS)


def copy_dir(root: Path, name: str) -> Path:
    """Return the folder of the copy of the source ``name``."""
    return shared_dir(root) / name


def read_lock(root: Path) -> tuple[LockEntry, ...]:
    """Read ``.codetenet/rules.lock``; no entries when the file is missing.

    Raises ``CodeTenetError`` when the file is not a valid lock file.
    """
    path = lock_path(root)
    if not path.is_file():
        return ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise _lock_error(f"it is not valid JSON ({error})") from error
    return _lock_entries(data)


def lock_json(entries: Iterable[LockEntry]) -> dict[str, Any]:
    """Return the content of a lock file with ``entries``."""
    return {
        "version": LOCK_VERSION,
        "sources": [asdict(entry) for entry in entries],
    }


def write_lock(root: Path, entries: Sequence[LockEntry]) -> None:
    """Write ``.codetenet/rules.lock`` with ``entries``, in their order."""
    text = json.dumps(lock_json(entries), indent=2, ensure_ascii=False) + "\n"
    lock_path(root).write_text(text, encoding="utf-8", newline="\n")


def copy_hash(folder: Path) -> CopyHash:
    """Return the number of files under ``folder`` and their hash.

    A symlink counts as a file whose content is the path it points to, so a
    symlink in a copy (sync never writes one) changes the hash.
    """
    digest = hashlib.sha256()
    files = _files(folder)
    for relative, path in files:
        digest.update(relative.encode("utf-8") + b"\0")
        digest.update(_content(path).replace(b"\r\n", b"\n") + b"\0")
    return CopyHash(files=len(files), hash=f"sha256:{digest.hexdigest()}")


def compare_sources(root: Path, sources: Sequence[Source]) -> Comparison:
    """Compare the config's ``sources`` with the lock and the copies.

    Runs no git. Raises ``CodeTenetError`` when the lock file is not valid.
    """
    entries = read_lock(root)
    by_name = {entry.name: entry for entry in entries}
    names = {source.name for source in sources}
    states = tuple(
        SourceState(
            source=source,
            entry=by_name.get(source.name),
            copy=_copy_hash_if_any(copy_dir(root, source.name)),
        )
        for source in sources
    )
    shared = shared_dir(root)
    folders = sorted(p.name for p in shared.iterdir()) if shared.is_dir() else []
    return Comparison(
        sources=states,
        entries=entries,
        extra_entries=tuple(e.name for e in entries if e.name not in names),
        extra_folders=tuple(name for name in folders if name not in names),
    )


def _content(path: Path) -> bytes:
    if path.is_symlink():
        return path.readlink().as_posix().encode("utf-8")
    return path.read_bytes()


def _copy_hash_if_any(folder: Path) -> CopyHash | None:
    return copy_hash(folder) if folder.is_dir() else None


def _files(folder: Path) -> list[tuple[str, Path]]:
    """Return every file under ``folder`` with its relative path, sorted by it.

    Symlinks count as files, also those to folders, which are not followed.
    """
    found: list[tuple[str, Path]] = []
    for parent, folders, names in folder.walk():
        linked = [name for name in folders if (parent / name).is_symlink()]
        for name in [*names, *linked]:
            path = parent / name
            found.append((path.relative_to(folder).as_posix(), path))
    return sorted(found)


def _state_problems(state: SourceState) -> list[Problem]:
    name = state.source.name
    if state.entry is None:
        return [
            Problem(
                _LOCK_FILE,
                f'there is no entry for the source "{name}" of {CONFIG_FILE}. '
                f"Run {SYNC_COMMAND}.",
            )
        ]
    if not state.pinned:
        return [
            Problem(
                _LOCK_FILE,
                f'the entry "{name}" has another git or folder than the source '
                f"in {CONFIG_FILE}. Run {SYNC_COMMAND}.",
            )
        ]
    where = f"{_SHARED_FOLDER}/{name}/"
    if state.copy is None:
        return [Problem(where, f"the copy is missing. Run {SYNC_COMMAND}.")]
    if not state.in_sync:
        return [
            Problem(
                where,
                f"the copy doesn't match {_LOCK_FILE}: a file in it was edited, "
                f"added or removed. Copies are never edited by hand: run "
                f"{SYNC_COMMAND} to restore it.",
            )
        ]
    return []


def _lock_entries(data: object) -> tuple[LockEntry, ...]:
    if not isinstance(data, dict) or set(data) != {"version", "sources"}:
        raise _lock_error('it must be a JSON object with "version" and "sources"')
    if data["version"] != LOCK_VERSION:
        raise _lock_error(
            f"its version is {data['version']!r}, and this CodeTenet reads "
            f"version {LOCK_VERSION}"
        )
    sources = data["sources"]
    if not isinstance(sources, list):
        raise _lock_error('"sources" must be a list')
    entries = tuple(_lock_entry(item, number) for number, item in enumerate(sources, 1))
    names = [entry.name for entry in entries]
    if len(set(names)) != len(names):
        raise _lock_error("it names a source twice")
    return entries


def _lock_entry(item: object, number: int) -> LockEntry:
    if not isinstance(item, dict) or set(item) != set(LOCK_FIELDS):
        raise _lock_error(
            f"source {number} must have exactly the fields {', '.join(LOCK_FIELDS)}"
        )
    texts_ok = all(isinstance(item[key], str) for key in LOCK_FIELDS if key != "files")
    files = item["files"]
    if not texts_ok or not isinstance(files, int) or isinstance(files, bool):
        raise _lock_error(f"source {number} has a field of the wrong type")
    if version_key(item["tag"]) is None:
        raise _lock_error(
            f'source {number} has the tag "{item["tag"]}", which is not a version '
            "tag such as v2.4.0"
        )
    return LockEntry(**{key: item[key] for key in LOCK_FIELDS})


def _lock_error(problem: str) -> CodeTenetError:
    return CodeTenetError(
        f"{_LOCK_FILE} is not a valid lock file: {problem}. Restore it with git "
        f"checkout -- {_LOCK_FILE}, or delete it and run {SYNC_COMMAND}, which "
        "pins every source to its newest tag."
    )
