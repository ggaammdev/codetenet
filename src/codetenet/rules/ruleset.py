"""Shared rule sets: the manifest ``codetenet-ruleset.toml`` and the rules beside it.

A rule set is a folder that holds the manifest and a ``rules/`` folder of
ordinary rule files; a rule's ID is its path under ``rules/``. A rule set
needs at least one rule file. The manifest must exist and may be empty. Its
settings are both optional:

- ``requires_codetenet``: the lowest CodeTenet version that can read the rule
  set, as three numbers such as ``"0.2.0"``;
- ``locked``: rule IDs, or ``<namespace>/*`` for a whole namespace, whose
  rules no recorded exception can switch off or lower. Each entry must match
  at least one rule of the set.

``load_rule_set`` loads a rule set and stops at the first problem.
``lint_rule_set`` and ``lint_rule_sets`` collect every problem instead, as
``rules lint`` does. Paths in messages are relative to the git root of the
rule set, with forward slashes; outside a git repository, relative to the rule
set's parent folder.
"""

import re
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from codetenet import __version__
from codetenet.errors import CodeTenetError
from codetenet.model import REPOSITORY_LAYER, Rule
from codetenet.rules.lint import Problem, error_problem, lint_and_load
from codetenet.rules.loader import (
    find_git_root,
    is_rule_id,
    load_rule_file,
    rule_files,
)

MANIFEST_NAME = "codetenet-ruleset.toml"
RULES_FOLDER = "rules"
MANIFEST_SETTINGS = ("requires_codetenet", "locked")
UPGRADE_COMMAND = "uv tool upgrade codetenet"
NO_RULE_FILE = (
    "the rule set has no rule file. Add at least one rule file (.md) under this "
    "folder, or remove the rule set."
)

_VERSION_RE = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")
_NAMESPACE_ENTRY_RE = re.compile(r"[a-z0-9][a-z0-9-]*/\*")
_LOCKED_EXAMPLE = 'for example locked = ["logging/no-personal-data", "money/*"]'


@dataclass(frozen=True)
class Manifest:
    """The settings of a rule set's ``codetenet-ruleset.toml``."""

    requires_codetenet: str | None = None
    """The lowest CodeTenet version that can read the rule set, or ``None``."""
    locked: tuple[str, ...] = ()
    """Rule IDs and ``<namespace>/*`` entries, as the manifest lists them."""

    def locks(self, rule_id: str) -> bool:
        """Return whether an entry of ``locked`` matches the rule ``rule_id``."""
        return any(_matches(entry, rule_id) for entry in self.locked)


@dataclass(frozen=True)
class RuleSetLint:
    """What linting one rule set found."""

    folder: Path
    prefix: Path
    """The rule set's folder as messages name it (see ``rule_set_prefix``)."""
    problems: tuple[Problem, ...]
    rules: tuple[Rule, ...]
    """Every rule that could be loaded, with ``source`` and ``locked`` set."""

    def rule_file(self, rule_id: str) -> str:
        """Return how messages name the file of the rule ``rule_id``."""
        return (self.prefix / RULES_FOLDER / f"{rule_id}.md").as_posix()


@dataclass(frozen=True)
class RuleSetsLint:
    """What linting several rule sets found."""

    problems: tuple[Problem, ...]
    rule_count: int
    set_count: int


def parse_version(text: str) -> tuple[int, int, int] | None:
    """Return the numbers of a version of three numbers such as ``0.2.0``.

    Returns ``None`` when ``text`` is not of that form.
    """
    match = _VERSION_RE.fullmatch(text)
    if match is None:
        return None
    return int(match[1]), int(match[2]), int(match[3])


def version_key(tag: str) -> tuple[int, int, int, int] | None:
    """Return a key that orders version tags, or ``None`` for other tags.

    Version tags are ``v1.2.3`` or ``1.2.3``, digits only. The newest has the
    highest numbers and, with equal numbers, starts with ``v``.
    """
    numbers = parse_version(tag.removeprefix("v"))
    return None if numbers is None else (*numbers, int(tag.startswith("v")))


def newest_tag(tags: Iterable[str]) -> str | None:
    """Return the newest version tag of ``tags``, or ``None`` if there is none."""
    keyed = [(key, tag) for tag in tags if (key := version_key(tag)) is not None]
    return max(keyed)[1] if keyed else None


def rule_set_prefix(folder: Path) -> Path:
    """Return the rule set's folder as messages name it.

    That is its path relative to the git root, ``Path(".")`` for a rule set at
    the root; outside a git repository, its own name.
    """
    resolved = folder.resolve()
    root = find_git_root(resolved)
    return resolved.relative_to(root) if root is not None else Path(resolved.name)


def read_manifest(folder: Path, prefix: Path | None = None) -> Manifest:
    """Read and validate the manifest of the rule set in ``folder``.

    Raises ``CodeTenetError`` naming the manifest when it is missing, can't be
    read, has an unknown setting or a setting of the wrong form. ``prefix`` is
    the rule set's folder in messages; by default ``rule_set_prefix(folder)``.
    """
    where = _manifest_where(rule_set_prefix(folder) if prefix is None else prefix)
    path = folder / MANIFEST_NAME
    if not path.is_file():
        raise CodeTenetError(
            f"{where}: the rule set's manifest is missing. Create this file next "
            f"to the {RULES_FOLDER}/ folder; it may be empty."
        )
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as error:
        raise CodeTenetError(
            f"{where}: the file is not valid UTF-8. Save it as UTF-8. ({error})"
        ) from error
    except tomllib.TOMLDecodeError as error:
        raise CodeTenetError(
            f"{where}: the file is not valid TOML: {error}. Correct the syntax "
            "there; an empty file is valid too."
        ) from error
    return _parse_manifest(data, where)


def check_engine_version(
    manifest: Manifest, where: str, installed: str = __version__
) -> None:
    """Raise when the rule set needs a newer CodeTenet than ``installed``.

    ``where`` is the manifest's path in the message.
    """
    required = manifest.requires_codetenet
    if required is None or _version_key(required) <= _version_key(installed):
        return
    raise CodeTenetError(
        f"{where}: this rule set needs CodeTenet {required} or later, and "
        f"{installed} is installed. Run {UPGRADE_COMMAND}, then try again."
    )


def locked_problems(manifest: Manifest, rule_ids: Iterable[str]) -> list[str]:
    """Return a reason for each ``locked`` entry that matches none of ``rule_ids``."""
    ids = list(rule_ids)
    return [
        f'the locked entry "{entry}" matches no rule of this rule set. '
        "Correct it, or remove it from locked."
        for entry in manifest.locked
        if not any(_matches(entry, rule_id) for rule_id in ids)
    ]


def mark_rules(rules: Iterable[Rule], manifest: Manifest, source: str) -> list[Rule]:
    """Return ``rules`` with ``source`` set and the locked ones marked."""
    return [
        replace(rule, source=source, locked=manifest.locks(rule.id)) for rule in rules
    ]


def load_rule_set(folder: Path, source: str, allow_empty: bool = False) -> list[Rule]:
    """Load the rules of the rule set in ``folder``, sorted by path.

    Each rule gets ``source`` and its ``locked`` mark. Raises
    ``CodeTenetError`` for the first problem: the manifest, an engine older
    than ``requires_codetenet``, a broken rule file, a rule set without a rule
    file (unless ``allow_empty``), or a ``locked`` entry that matches no rule.
    """
    prefix = rule_set_prefix(folder)
    manifest = read_manifest(folder)
    check_engine_version(manifest, _manifest_where(prefix))
    rules_dir = folder / RULES_FOLDER
    paths = _rule_paths(rules_dir)
    if not paths and not allow_empty:
        raise CodeTenetError(f"{_rules_where(prefix)}: {NO_RULE_FILE}")
    rules = [load_rule_file(path, rules_dir, prefix / RULES_FOLDER) for path in paths]
    reasons = locked_problems(manifest, (rule.id for rule in rules))
    if reasons:
        raise CodeTenetError(f"{_manifest_where(prefix)}: {reasons[0]}")
    return mark_rules(rules, manifest, source)


def lint_rule_set(
    folder: Path, source: str = REPOSITORY_LAYER, prefix: Path | None = None
) -> RuleSetLint:
    """Lint the rule set in ``folder`` and collect every problem.

    The checks: the manifest, this engine's version against
    ``requires_codetenet``, that the set has a rule file, every rule file with
    the checks of ``rules lint``, and that each ``locked`` entry matches a
    rule. When the set needs a newer CodeTenet, that is the only problem
    reported, because this engine may misread the newer rule files. ``prefix``
    is the rule set's folder in messages; by default ``rule_set_prefix(folder)``.
    """
    if not folder.is_dir():
        raise CodeTenetError(
            f"The rule set folder {folder.as_posix()} does not exist. Pass the "
            f"folder that holds {MANIFEST_NAME} and the {RULES_FOLDER}/ folder."
        )
    if prefix is None:
        prefix = rule_set_prefix(folder)
    where = _manifest_where(prefix)
    problems: list[Problem] = []
    manifest: Manifest | None = None
    try:
        manifest = read_manifest(folder, prefix)
    except CodeTenetError as error:
        problems.append(error_problem(error, where))
    if manifest is not None:
        try:
            check_engine_version(manifest, where)
        except CodeTenetError as error:
            return RuleSetLint(folder, prefix, (error_problem(error, where),), ())
    rule_problems, rules, rule_ids = _lint_rule_files(folder, prefix)
    problems += rule_problems
    if manifest is not None:
        problems += [Problem(where, r) for r in locked_problems(manifest, rule_ids)]
    rules = mark_rules(rules, manifest or Manifest(), source)
    return RuleSetLint(folder, prefix, tuple(problems), tuple(rules))


def lint_rule_sets(folders: Sequence[Path]) -> RuleSetsLint:
    """Lint each rule set like ``lint_rule_set``, and check that no rule ID is in
    two of them. A folder given twice is linted once."""
    unique: dict[Path, Path] = {}
    for folder in folders:
        unique.setdefault(folder.resolve(), folder)
    checked = [lint_rule_set(folder) for folder in unique.values()]
    problems = [problem for lint in checked for problem in lint.problems]
    problems += id_clashes(
        (rule.id, lint.rule_file(rule.id)) for lint in checked for rule in lint.rules
    )
    return RuleSetsLint(
        problems=tuple(problems),
        rule_count=sum(len(lint.rules) for lint in checked),
        set_count=len(checked),
    )


def id_clashes(files: Iterable[tuple[str, str]]) -> list[Problem]:
    """Return a problem for each rule whose ID an earlier rule already has.

    ``files`` holds ``(rule ID, file)`` pairs, in the order of the rule
    sets. Each problem names the later file and the earlier one.
    """
    first: dict[str, str] = {}
    problems: list[Problem] = []
    for rule_id, where in files:
        earlier = first.setdefault(rule_id, where)
        if earlier != where:
            problems.append(
                Problem(
                    where,
                    f"the id '{rule_id}' is also used by {earlier}. Rule IDs must "
                    "be unique across rule sets: rename one of the two rules.",
                )
            )
    return problems


def _parse_manifest(data: dict[str, Any], where: str) -> Manifest:
    unknown = sorted(set(data) - set(MANIFEST_SETTINGS))
    if unknown:
        raise CodeTenetError(
            f"{where}: unknown setting(s) {', '.join(unknown)}. Remove or correct "
            f"them; the settings are {', '.join(MANIFEST_SETTINGS)}."
        )
    return Manifest(
        requires_codetenet=_required_version(data.get("requires_codetenet"), where),
        locked=_locked(data.get("locked", []), where),
    )


def _required_version(value: object, where: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or parse_version(value) is None:
        raise CodeTenetError(
            f"{where}: requires_codetenet must be a version of three numbers in "
            'quotes, for example requires_codetenet = "0.2.0".'
        )
    return value


def _locked(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(e, str) for e in value):
        raise CodeTenetError(
            f"{where}: locked must be a list of rule IDs in quotes, {_LOCKED_EXAMPLE}."
        )
    for entry in value:
        if not (is_rule_id(entry) or _NAMESPACE_ENTRY_RE.fullmatch(entry)):
            raise CodeTenetError(
                f'{where}: the locked entry "{entry}" is neither a rule ID '
                "(<namespace>/<slug>) nor a whole namespace (<namespace>/*). "
                f"Correct it, {_LOCKED_EXAMPLE}."
            )
    return tuple(value)


def _matches(entry: str, rule_id: str) -> bool:
    if entry.endswith("/*"):
        return rule_id.startswith(entry[:-1])
    return rule_id == entry


def _version_key(version: str) -> tuple[int, ...]:
    """The first three numbers of ``version``, for comparing versions."""
    return tuple(int(number) for number in re.findall(r"[0-9]+", version)[:3])


def _rule_paths(rules_dir: Path) -> list[Path]:
    """Return the rule files of a rule set; none when ``rules/`` is missing."""
    return rule_files(rules_dir) if rules_dir.is_dir() else []


def _lint_rule_files(
    folder: Path, prefix: Path
) -> tuple[list[Problem], list[Rule], list[str]]:
    """Lint a rule set's rule files.

    Returns the problems, the rules that could be loaded, and the IDs that the
    files' paths give, so that ``locked`` entries naming a broken rule file
    still count as matched.
    """
    rules_dir = folder / RULES_FOLDER
    paths = _rule_paths(rules_dir)
    if not paths:
        return [Problem(_rules_where(prefix), NO_RULE_FILE)], [], []
    problems, rules = lint_and_load(paths, rules_dir, prefix / RULES_FOLDER)
    ids = [path.relative_to(rules_dir).with_suffix("").as_posix() for path in paths]
    return problems, rules, ids


def _manifest_where(prefix: Path) -> str:
    return (prefix / MANIFEST_NAME).as_posix()


def _rules_where(prefix: Path) -> str:
    return f"{(prefix / RULES_FOLDER).as_posix()}/"
