"""``codetenet rules sync``: bring the rule sets the config names into the repository.

The only module that fetches anything (Architecture rule 1): it alone calls
the two git functions of ``change/git.py`` that reach a rules repository.

Version tags are ``v1.2.3`` or ``1.2.3``, digits only; other tags are ignored.
The newest has the highest numbers and, with equal numbers, starts with ``v``.

For each source of the config: ``--pin NAME=TAG`` moves it to that tag, and
``--update`` (every source, or the named ones) to its newest tag. Otherwise a
source whose lock entry has the same name, git and folder keeps its tag, and
is fetched only when its copy is missing or doesn't match the lock, and a new
or changed source takes its newest tag. When nothing needs fetching, git is
not run at all.

All or nothing: the rule sets are fetched into
``.codetenet/.runs/sync-<run-id>/`` and validated there together with the
copies that are kept, the repository's own rule IDs and the exceptions. Only
when there is no problem are the folders under ``.codetenet/shared/``
replaced, what the config no longer names removed, and the lock written.
Otherwise nothing changes and every problem is listed. The temporary folder
is always removed.
"""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from codetenet.change.config import Config, load_config
from codetenet.change.git import fetch_rule_set, git_address, remote_tags
from codetenet.change.runs import remove_tree, temporary_folder
from codetenet.errors import CodeTenetError
from codetenet.model import Rule, Source
from codetenet.rules.layers import (
    exception_problems,
    own_rule_files,
    repository_clashes,
)
from codetenet.rules.loader import find_git_root
from codetenet.rules.ruleset import (
    MANIFEST_NAME,
    RULES_FOLDER,
    RuleSetLint,
    id_clashes,
    lint_rule_set,
    newest_tag,
    version_key,
)
from codetenet.rules.sources import (
    CONFIG_FILE,
    SYNC_COMMAND,
    Comparison,
    LockEntry,
    SourceState,
    compare_sources,
    copy_dir,
    copy_hash,
    lock_path,
    shared_dir,
    write_lock,
)
from codetenet.rules.sync_report import SourceResult, SyncResult, sync_failure

TEMP_PREFIX = "sync"


@dataclass(frozen=True)
class SyncOptions:
    """What ``--update`` and ``--pin`` ask for."""

    update: tuple[str, ...] | None = None
    """``None`` without ``--update``; else the named sources, ``()`` for all."""
    pins: tuple[tuple[str, str], ...] = ()
    """``(name, tag)`` for each ``--pin NAME=TAG``."""

    def updates(self, name: str) -> bool:
        """Whether ``--update`` moves the source ``name`` to its newest tag."""
        return self.update is not None and (not self.update or name in self.update)

    def pin(self, name: str) -> str | None:
        """The tag ``--pin`` gives the source ``name``, if any."""
        return dict(self.pins).get(name)


def sync_options(update: Sequence[str] | None, pins: Sequence[str]) -> SyncOptions:
    """Return the options for ``--update [NAME...]`` and ``--pin NAME=TAG``."""
    pairs: dict[str, str] = {}
    for value in pins:
        name, equals, tag = value.partition("=")
        if not (equals and name and tag):
            raise CodeTenetError(
                f'--pin "{value}" must be written as NAME=TAG, for example '
                "--pin company=v2.4.0."
            )
        if version_key(tag) is None:
            raise CodeTenetError(
                f'--pin {value}: "{tag}" is not a version tag. Pin a tag of the '
                "form v2.4.0 or 2.4.0."
            )
        if name in pairs:
            raise CodeTenetError(f'--pin names "{name}" twice. Pin each source once.')
        pairs[name] = tag
    return SyncOptions(
        update=None if update is None else tuple(update), pins=tuple(pairs.items())
    )


def sync_rule_sets(start: Path, options: SyncOptions) -> SyncResult:
    """Sync the rule sets of the repository that holds ``start``.

    Raises ``CodeTenetError`` listing every problem; then nothing has changed.
    """
    root = find_git_root(start)
    if root is None:
        raise CodeTenetError(
            f"{start} is not inside a git repository. Run {SYNC_COMMAND} inside "
            f"the code repository whose {CONFIG_FILE} names the rule sets."
        )
    config = load_config(start, root)
    _check_names(options, config.sources)
    run = _Run(root, config, options, compare_sources(root, config.sources))
    plans = [run.plan(state) for state in run.comparison.sources]
    if not any(plan.tag is not None for plan in plans):
        return run.finish(plans)
    with temporary_folder(root, TEMP_PREFIX) as temp:
        run.temp = temp
        return run.finish(plans)


@dataclass(frozen=True)
class _Plan:
    state: SourceState
    tag: str | None = None
    """The tag to fetch; ``None`` when the copy is kept or a problem stopped it."""
    keep: bool = False


@dataclass(frozen=True)
class _Layer:
    state: SourceState
    entry: LockEntry
    lint: RuleSetLint
    fetched: bool

    @property
    def label(self) -> str:
        return f"{self.entry.name} {self.entry.tag}"


@dataclass
class _Run:
    root: Path
    config: Config
    options: SyncOptions
    comparison: Comparison
    temp: Path | None = None
    problems: list[str] = field(default_factory=list)
    tags: dict[str, list[str] | CodeTenetError] = field(default_factory=dict)
    clones: dict[tuple[str, str], tuple[Path, str] | CodeTenetError] = field(
        default_factory=dict
    )

    def plan(self, state: SourceState) -> _Plan:
        """Choose the source's tag; runs ``git ls-remote`` only when needed."""
        name, entry = state.source.name, state.entry
        current = entry.tag if entry is not None and state.in_sync else None
        pin = self.options.pin(name)
        if pin is not None:
            if pin == current:
                return _Plan(state, keep=True)
            return _Plan(state, tag=pin if self._has_tag(state.source, pin) else None)
        if entry is not None and state.pinned and not self.options.updates(name):
            if current is not None:
                return _Plan(state, keep=True)
            return _Plan(state, tag=entry.tag)
        newest = self._newest(state.source)
        if newest is not None and newest == current:
            return _Plan(state, keep=True)
        return _Plan(state, tag=newest)

    def finish(self, plans: Sequence[_Plan]) -> SyncResult:
        """Fetch and validate everything, then change the repository or raise."""
        layers = [layer for plan in plans if (layer := self._layer(plan))]
        complete = len(layers) == len(plans) and not self.problems
        self._validate(layers, complete)
        if self.problems:
            raise sync_failure(self.problems)
        return self._apply(layers)

    def _layer(self, plan: _Plan) -> _Layer | None:
        source = plan.state.source
        if plan.keep and plan.state.entry is not None:
            folder = copy_dir(self.root, source.name)
            lint = lint_rule_set(folder, source.name, Path(source.folder))
            return _Layer(plan.state, plan.state.entry, lint, fetched=False)
        return None if plan.tag is None else self._fetch(plan.state, plan.tag)

    def _fetch(self, state: SourceState, tag: str) -> _Layer | None:
        source = state.source
        clone = self._clone(source, tag)
        if clone is None or self.temp is None:
            return None
        folder, commit = clone
        rule_set = folder / source.folder
        if not (rule_set.is_dir() and rule_set.resolve().is_relative_to(folder)):
            self.problems.append(
                f'{source.name} {tag}: the rules repository has no folder "'
                f'{source.folder}". Correct folder in the [[sources]] entry "'
                f'{source.name}" of {CONFIG_FILE}, or leave it out for a rule set '
                "at the repository's root."
            )
            return None
        staged = self.temp / "copies" / source.name
        _copy_rule_set(rule_set, staged)
        copied = copy_hash(staged)
        entry = LockEntry(
            source.name,
            source.git,
            source.folder,
            tag,
            commit,
            copied.files,
            copied.hash,
        )
        lint = lint_rule_set(staged, source.name, Path(source.folder))
        return _Layer(state, entry, lint, fetched=True)

    def _clone(self, source: Source, tag: str) -> tuple[Path, str] | None:
        address = git_address(source.git, self.root)
        if (address, tag) not in self.clones and self.temp is not None:
            dest = self.temp / f"clone-{len(self.clones) + 1}"
            try:
                fetched = (dest.resolve(), fetch_rule_set(address, tag, dest))
            except CodeTenetError as error:
                self.clones[address, tag] = error
            else:
                self.clones[address, tag] = fetched
        return self._cached(self.clones.get((address, tag)), source)

    def _version_tags(self, source: Source) -> list[str] | None:
        address = git_address(source.git, self.root)
        if address not in self.tags:
            try:
                tags = remote_tags(address)
            except CodeTenetError as error:
                self.tags[address] = error
            else:
                self.tags[address] = [t for t in tags if version_key(t) is not None]
        return self._cached(self.tags[address], source)

    def _cached[T](self, value: T | CodeTenetError | None, source: Source) -> T | None:
        if isinstance(value, CodeTenetError):
            self.problems.append(f"{source.name}: {value}")
            return None
        return value

    def _newest(self, source: Source) -> str | None:
        tags = self._version_tags(source)
        newest = None if tags is None else newest_tag(tags)
        if tags is not None and newest is None:
            self.problems.append(
                f"{source.name}: the rules repository {source.git} has no version "
                "tag such as v1.0.0 (tags of other forms are ignored). Tag a "
                f"release there, push the tag, then run {SYNC_COMMAND} again."
            )
        return newest

    def _has_tag(self, source: Source, tag: str) -> bool:
        tags = self._version_tags(source)
        if tags is None or tag in tags:
            return tags is not None
        known = ", ".join(sorted(tags, key=version_key))
        hint = (
            f"Pin one of its version tags: {known}."
            if known
            else "It has no version tag yet: tag a release there first."
        )
        self.problems.append(
            f"{source.name}: --pin {source.name}={tag}: the rules repository "
            f"{source.git} has no tag {tag}. {hint}"
        )
        return False

    def _validate(self, layers: Sequence[_Layer], complete: bool) -> None:
        for layer in layers:
            self.problems += [
                f"{p.file} ({layer.label}): {p.reason}" for p in layer.lint.problems
            ]
        named = [
            (rule.id, f"{layer.lint.rule_file(rule.id)} ({layer.label})")
            for layer in layers
            for rule in layer.lint.rules
        ]
        self.problems += [f"{p.file}: {p.reason}" for p in id_clashes(named)]
        own = own_rule_files(self.root)
        self.problems += [
            f"{p.file}: {p.reason}" for p in repository_clashes(named, own)
        ]
        if complete and not self.problems:
            shared: list[Rule] = [rule for layer in layers for rule in layer.lint.rules]
            self.problems += [
                f"{p.file}: {p.reason}"
                for p in exception_problems(self.config.exceptions, shared, own)
            ]

    def _apply(self, layers: Sequence[_Layer]) -> SyncResult:
        for layer in layers:
            if layer.fetched:
                dest = copy_dir(self.root, layer.entry.name)
                remove_tree(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                layer.lint.folder.rename(dest)
        for name in self.comparison.extra_folders:
            _remove(copy_dir(self.root, name))
        entries = tuple(layer.entry for layer in layers)
        if not entries:
            lock_path(self.root).unlink(missing_ok=True)
            remove_tree(shared_dir(self.root))
        elif entries != self.comparison.entries:
            write_lock(self.root, entries)
        removed = set(self.comparison.extra_entries) | set(
            self.comparison.extra_folders
        )
        return SyncResult(
            sources=tuple(_result(layer) for layer in layers),
            removed=tuple(sorted(removed)),
        )


def _check_names(options: SyncOptions, sources: Sequence[Source]) -> None:
    names = [source.name for source in sources]
    asked = [("--update", name) for name in options.update or ()]
    asked += [("--pin", name) for name, _tag in options.pins]
    for option, name in asked:
        if name not in names:
            known = (
                f"The sources are: {', '.join(names)}."
                if names
                else f"{CONFIG_FILE} has no [[sources]] yet: add one first."
            )
            raise CodeTenetError(
                f'{option} names "{name}", which is not a source in {CONFIG_FILE}. '
                + known
            )


def _copy_rule_set(rule_set: Path, dest: Path) -> None:
    """Copy the manifest and every regular ``.md`` file under ``rules/``.

    Symlinks are neither copied nor followed.
    """
    dest.mkdir(parents=True)
    manifest = rule_set / MANIFEST_NAME
    if manifest.is_file() and not manifest.is_symlink():
        shutil.copyfile(manifest, dest / MANIFEST_NAME)
    rules = rule_set / RULES_FOLDER
    if not rules.is_dir() or rules.is_symlink():
        return
    for folder, _folders, names in rules.walk():
        for path in (folder / name for name in names):
            if path.suffix == ".md" and path.is_file() and not path.is_symlink():
                target = dest / RULES_FOLDER / path.relative_to(rules)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        remove_tree(path)
    else:
        path.unlink()


def _result(layer: _Layer) -> SourceResult:
    return SourceResult(
        entry=layer.entry,
        previous=layer.state.entry,
        fetched=layer.fetched,
        rules=len(layer.lint.rules),
        locked=sum(rule.locked for rule in layer.lint.rules),
    )
