"""The layers: the shared rule sets and the repository's own rules.

Every command but ``codetenet rules sync`` loads its rules here, from local
files only, unless ``--rules-dir`` names one rules folder. Nothing here runs
git or fetches anything.

- Without ``[[sources]]`` in the config, the rules are those of the
  ``.codetenet/rules/`` folder found walking up from the current folder, in
  path order, as in 0.1.0. A lock entry or a folder under
  ``.codetenet/shared/`` is then an error.
- With sources, the copy of each source under ``.codetenet/shared/`` must
  match ``.codetenet/rules.lock``, and its manifest must allow this engine.
  The repository's own rules are in ``.codetenet/rules/`` at the root, which
  may be missing. The rules of every layer are sorted by ID.

A rule ID may be in one layer only, and a repository's own rule can't have the
ID of a shared rule. A recorded exception (``[[exceptions]]`` in the config)
needs the rules of every layer: its rule must be a shared rule, not one of the
repository's own, and not locked; and ``should`` lowers only a ``must`` rule.
``.codetenet/config.toml`` itself checks an exception's own settings.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from codetenet.change.config import Config, load_config
from codetenet.errors import CodeTenetError
from codetenet.model import Rule, RuleException, Source
from codetenet.rules.lint import Problem, lint_files
from codetenet.rules.loader import (
    RULES_DIR_PARTS,
    display_path,
    find_git_root,
    find_rules_dir,
    load_rules,
    locate_rules_dir,
    rule_files,
    rules_dir_prefix,
)
from codetenet.rules.ruleset import (
    RuleSetLint,
    id_clashes,
    lint_rule_set,
    load_rule_set,
)
from codetenet.rules.sources import (
    CONFIG_FILE,
    SYNC_COMMAND,
    LockEntry,
    compare_sources,
    copy_dir,
)


@dataclass(frozen=True)
class SharedRules:
    """The config, and the rules of its sources, checked against the lock."""

    root: Path | None
    """The repository's root, the first folder up with a ``.git`` entry."""
    config: Config
    rules: tuple[Rule, ...]
    """The rules of every source, in the config's order, each source's by path."""
    files: tuple[tuple[str, str], ...]
    """``(rule ID, file)`` of each shared rule, the file relative to the root."""
    entries: tuple[LockEntry, ...]
    """The lock entry of each source, in the config's order."""

    def own_rules_dir(self, start: Path) -> Path | None:
        """Return the repository's own rules folder, or ``None`` when it is missing.

        Without sources, the one found walking up from ``start``, as in 0.1.0;
        with sources, ``.codetenet/rules/`` at the root.
        """
        if not self.config.sources or self.root is None:
            return locate_rules_dir(start)
        folder = self.root.joinpath(*RULES_DIR_PARTS)
        return folder if folder.is_dir() else None


@dataclass(frozen=True)
class Layers:
    """The rules of every layer, loaded as one set."""

    rules: tuple[Rule, ...]
    """Without sources in path order, as in 0.1.0; with sources sorted by ID."""
    rules_dir: Path | None
    """The repository's own rules folder, or ``None`` when it is missing."""
    sources: tuple[Source, ...]
    exceptions: tuple[RuleException, ...]
    entries: tuple[LockEntry, ...]
    """The lock entry of each source, in the config's order."""

    @property
    def shared(self) -> bool:
        """Whether the config names sources, so there are shared rules."""
        return bool(self.sources)


@dataclass(frozen=True)
class LayersLint:
    """What ``rules lint`` found in every layer."""

    problems: tuple[Problem, ...]
    rule_count: int
    layer_count: int
    """The number of layers; ``0`` when the config has no sources."""

    @property
    def clean_text(self) -> str:
        """The line ``rules lint`` prints when there is no problem."""
        if not self.layer_count:
            return f"{self.rule_count} rules, no problems."
        return f"{self.rule_count} rules in {self.layer_count} layer(s), no problems."


def load_shared_rules(start: Path) -> SharedRules:
    """Read the config found from ``start`` and load the rules of its sources.

    Raises ``CodeTenetError`` when the config, the lock and the copies don't
    agree (listing every disagreement, each with the advice to run
    ``codetenet rules sync``), when a rule set needs a newer CodeTenet or
    can't be loaded, and when two sources share a rule ID.
    """
    root = find_git_root(start)
    config = load_config(start, root)
    if not config.sources:
        if root is not None:
            raise_problems(compare_sources(root, ()).problems())
        return SharedRules(root, config, (), (), ())
    root = _require_root(root, start)
    comparison = compare_sources(root, config.sources)
    raise_problems(comparison.problems())
    rules = [
        rule
        for state in comparison.sources
        for rule in load_rule_set(copy_dir(root, state.source.name), state.source.name)
    ]
    files = tuple(
        (rule.id, rule.source_path.relative_to(root).as_posix()) for rule in rules
    )
    raise_problems(id_clashes(files))
    entries = tuple(
        state.entry for state in comparison.sources if state.entry is not None
    )
    return SharedRules(root, config, tuple(rules), files, entries)


def load_layers(start: Path) -> Layers | None:
    """Load the rules of every layer for the repository that holds ``start``.

    Returns ``None`` when the config has no sources and there is no rules
    folder. Raises ``CodeTenetError`` for the problems of
    ``load_shared_rules``, the first broken rule file of the repository's
    own, an own rule with the ID of a shared rule (naming both files), and an
    exception its rule can't take.
    """
    shared = load_shared_rules(start)
    rules_dir = shared.own_rules_dir(start)
    own = load_rules(rules_dir) if rules_dir is not None else []
    files = folder_rule_files(rules_dir) if rules_dir is not None else {}
    raise_problems(_layer_problems(shared, files))
    if not shared.config.sources:
        if rules_dir is None:
            return None
        rules = own
    else:
        rules = sorted([*shared.rules, *own], key=lambda rule: rule.id)
    return Layers(
        rules=tuple(rules),
        rules_dir=rules_dir,
        sources=shared.config.sources,
        exceptions=shared.config.exceptions,
        entries=shared.entries,
    )


def lint_layers(start: Path) -> LayersLint:
    """Collect every problem of every layer, as ``rules lint`` reports them.

    Besides the rule files: the disagreements of the config, the lock and the
    copies, each rule set's manifest and engine version, rule IDs in two
    layers, and the exceptions. Raises ``CodeTenetError`` only when the
    config can't be read, or when it has no sources and there is no rules
    folder.
    """
    root = find_git_root(start)
    config = load_config(start, root)
    if not config.sources:
        return _lint_own(start, root, config)
    root = _require_root(root, start)
    comparison = compare_sources(root, config.sources)
    lints = [
        lint_rule_set(copy_dir(root, state.source.name), state.source.name)
        for state in comparison.sources
        if state.in_sync
    ]
    problems = comparison.problems() + _shared_problems(lints)
    rules_dir = root.joinpath(*RULES_DIR_PARTS)
    own = folder_rule_files(rules_dir) if rules_dir.is_dir() else {}
    if own:
        problems += lint_files(rule_files(rules_dir), rules_dir)
    named = [
        (rule.id, lint.rule_file(rule.id)) for lint in lints for rule in lint.rules
    ]
    problems += repository_clashes(named, own)
    if len(lints) == len(config.sources) and not any(lint.problems for lint in lints):
        shared = [rule for lint in lints for rule in lint.rules]
        problems += exception_problems(config.exceptions, shared, own)
    return LayersLint(
        problems=tuple(problems),
        rule_count=len(named) + len(own),
        layer_count=len(config.sources) + int(rules_dir.is_dir()),
    )


def raise_problems(problems: Sequence[Problem]) -> None:
    """Raise one ``CodeTenetError`` that lists ``problems``, if there are any."""
    lines = [f"{problem.file}: {problem.reason}" for problem in problems]
    if len(lines) == 1:
        raise CodeTenetError(lines[0])
    if lines:
        raise CodeTenetError(
            "\n".join(
                [
                    f"The rules can't be loaded, because of {len(lines)} problems:",
                    *(f"  - {line}" for line in lines),
                ]
            )
        )


def own_rule_files(root: Path) -> dict[str, str]:
    """Return the IDs of the repository's own rules with their files.

    Those are the rules in ``.codetenet/rules/`` at ``root``, as
    ``folder_rule_files`` gives them. No rules folder means no rules.
    """
    rules_dir = root.joinpath(*RULES_DIR_PARTS)
    return folder_rule_files(rules_dir) if rules_dir.is_dir() else {}


def folder_rule_files(rules_dir: Path) -> dict[str, str]:
    """Return the IDs of the rules in ``rules_dir`` with their files.

    The IDs come from the files' paths, so a rule file that doesn't load
    still counts. The files are named as messages name them: relative to the
    git root, with forward slashes.
    """
    prefix = rules_dir_prefix(rules_dir)
    return {
        path.relative_to(rules_dir).with_suffix("").as_posix(): display_path(
            path, rules_dir, prefix
        )
        for path in rule_files(rules_dir)
    }


def repository_clashes(
    shared: Iterable[tuple[str, str]], own: Mapping[str, str]
) -> list[Problem]:
    """Return a problem for each of the repository's own rules whose ID a shared
    rule has.

    ``shared`` holds ``(rule ID, file)`` pairs of the shared rules, ``own``
    the repository's rule IDs with their files.
    """
    first: dict[str, str] = {}
    for rule_id, where in shared:
        first.setdefault(rule_id, where)
    return [
        Problem(
            file,
            f"the id '{rule_id}' is also used by the shared rule {first[rule_id]}. "
            "A repository's own rule can't have the ID of a shared rule: rename or "
            f"remove {file}. To change how the shared rule applies here, record an "
            f"exception in {CONFIG_FILE}.",
        )
        for rule_id, file in own.items()
        if rule_id in first
    ]


def exception_problems(
    exceptions: Sequence[RuleException],
    shared: Iterable[Rule],
    repository_ids: Iterable[str],
) -> list[Problem]:
    """Return a problem for each exception its rule can't take.

    ``shared`` holds the rules of every source and ``repository_ids`` the IDs
    of the repository's own rules. Problems name the config file and the
    exception's entry number.
    """
    by_id = {rule.id: rule for rule in shared}
    own = set(repository_ids)
    problems: list[Problem] = []
    for number, exception in enumerate(exceptions, start=1):
        reason = _reason(exception, by_id.get(exception.rule), exception.rule in own)
        if reason is not None:
            problems.append(
                Problem(CONFIG_FILE, f"[[exceptions]] entry {number}: {reason}")
            )
    return problems


def _layer_problems(shared: SharedRules, own: Mapping[str, str]) -> list[Problem]:
    """Own rules with a shared rule's ID, and exceptions their rule can't take."""
    problems = repository_clashes(shared.files, own)
    problems += exception_problems(shared.config.exceptions, shared.rules, own)
    return problems


def _lint_own(start: Path, root: Path | None, config: Config) -> LayersLint:
    """Lint the rules folder found from ``start`` when the config has no sources."""
    rules_dir = find_rules_dir(start)
    problems = compare_sources(root, ()).problems() if root is not None else []
    paths = rule_files(rules_dir)
    problems += lint_files(paths, rules_dir)
    own = folder_rule_files(rules_dir)
    problems += exception_problems(config.exceptions, (), own)
    return LayersLint(tuple(problems), len(paths), 0)


def _shared_problems(lints: Sequence[RuleSetLint]) -> list[Problem]:
    """The problems of each rule set, then rule IDs that two of them share."""
    problems = [problem for lint in lints for problem in lint.problems]
    problems += id_clashes(
        (rule.id, lint.rule_file(rule.id)) for lint in lints for rule in lint.rules
    )
    return problems


def _require_root(root: Path | None, start: Path) -> Path:
    if root is None:
        raise CodeTenetError(
            f"{CONFIG_FILE} names rule sets in [[sources]], but {start.resolve()} "
            f"is not inside a git repository, where {SYNC_COMMAND} puts their "
            "copies. Run this command inside the code repository."
        )
    return root


def _reason(exception: RuleException, rule: Rule | None, own: bool) -> str | None:
    name = exception.rule
    if rule is None and own:
        return (
            f'rule "{name}" is one of the repository\'s own rules in '
            ".codetenet/rules/. Exceptions are only for shared rules: change the "
            "rule file itself, and remove the exception."
        )
    if rule is None:
        return (
            f'rule "{name}" is not a rule of any source. Correct the rule ID, or '
            "remove the exception."
        )
    if rule.locked:
        return (
            f'rule "{name}" is locked by the source "{rule.source}", so no '
            "exception can switch it off or lower it. Remove the exception; a "
            "codetenet: allow comment can still allow a single line."
        )
    if exception.action == "should" and rule.severity == "should":
        return (
            f'action "should" lowers a must rule, and "{name}" is already a '
            'should rule. Remove the exception, or use action = "off".'
        )
    return None
