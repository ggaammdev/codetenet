"""Read and validate ``.codetenet/config.toml``. The only module that reads it.

Every setting is optional: ``base_branch``, ``exclude``, and for shared rule
sets ``[[sources]]`` and ``[[exceptions]]``. What can be checked without the
rules is checked here: setting names and types, source names, the ``git`` and
``folder`` values, globs, each exception's ``action`` and ``reason``. Whether
an exception's rule exists, is shared and is not locked needs the rules, so
that is checked where the rules are loaded.
"""

import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import pathspec

from codetenet.errors import CodeTenetError
from codetenet.model import EXCEPTION_ACTIONS, REPOSITORY_LAYER, RuleException, Source

CONFIG_PARTS = (".codetenet", "config.toml")
SETTINGS = ("base_branch", "exclude", "sources", "exceptions")
SOURCE_SETTINGS = ("name", "git", "folder", "paths")
EXCEPTION_SETTINGS = ("rule", "action", "reason", "paths")

_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
_GIT_EXAMPLE = '"https://git.example.com/acme/coding-rules.git"'

SHARED_RULES_NOT_YET = (
    ".codetenet/config.toml names shared rule sets ([[sources]] or [[exceptions]]). "
    "They need a later version of CodeTenet: this one reads the settings but "
    "can't load shared rules yet, so it stops instead of checking without them. "
    "Remove those settings for now, or pass --rules-dir to use one rules folder "
    "only."
)
"""Temporary: the message of ``refuse_shared_rules``."""


@dataclass(frozen=True)
class Config:
    """Settings from ``.codetenet/config.toml``. Every setting is optional.

    ``sources`` keeps the config's order, which is the order of the layers.
    """

    base_branch: str | None = None
    exclude: tuple[str, ...] = ()
    sources: tuple[Source, ...] = ()
    exceptions: tuple[RuleException, ...] = ()

    @property
    def has_shared_rules(self) -> bool:
        """Whether the config names sources or exceptions."""
        return bool(self.sources or self.exceptions)


def load_config(start: Path, root: Path | None = None) -> Config:
    """Read and validate the settings, or return the defaults without a config file.

    The file is searched for walking up from ``start``. The walk stops at
    ``root``, the repository root, or without one at the first folder that
    holds a ``.git`` entry. Problems raise ``CodeTenetError`` naming the setting.
    """
    located = _locate(start, root)
    if located is None:
        return Config()
    path, where = located
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise CodeTenetError(
            f"{where} is not valid TOML: {error}. Fix the file or remove it."
        ) from error
    return _parse(data, where)


def refuse_shared_rules(start: Path) -> None:
    """Stop when the config names sources or exceptions.

    Temporary, until shared rule sets are loaded: without this, a check would
    silently ignore them. Called only where rules are loaded without
    ``--rules-dir``.
    """
    if load_config(start).has_shared_rules:
        raise CodeTenetError(SHARED_RULES_NOT_YET)


def _locate(start: Path, root: Path | None) -> tuple[Path, str] | None:
    """Return the config file and its path for messages, relative to where the
    walk stops, or ``None``."""
    start = start.resolve()
    folders: list[Path] = []
    for folder in (start, *start.parents):
        folders.append(folder)
        if folder == root or (root is None and (folder / ".git").exists()):
            break
    for folder in folders:
        candidate = folder.joinpath(*CONFIG_PARTS)
        if candidate.is_file():
            return candidate, candidate.relative_to(folders[-1]).as_posix()
    return None


def _parse(data: dict[str, Any], where: str) -> Config:
    unknown = sorted(set(data) - set(SETTINGS))
    if unknown:
        raise CodeTenetError(
            f"{where}: unknown setting(s) {', '.join(unknown)}. Remove or correct "
            f"them; the settings are {', '.join(SETTINGS)}."
        )
    sources = tuple(
        _source(entry, label) for label, entry in _tables(data, "sources", where)
    )
    _check_unique_names(sources, where)
    return Config(
        base_branch=_base_branch(data.get("base_branch"), where),
        exclude=_exclude(data.get("exclude", []), where),
        sources=sources,
        exceptions=tuple(
            _exception(entry, label)
            for label, entry in _tables(data, "exceptions", where)
        ),
    )


def _base_branch(value: object, where: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CodeTenetError(
            f'{where}: base_branch must be a branch name, for example "main".'
        )
    return value.strip()


def _exclude(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise CodeTenetError(
            f'{where}: exclude must be a list of globs, for example ["generated/**"].'
        )
    _check_globs(value, f"{where}: exclude")
    return tuple(value)


def _tables(
    data: dict[str, Any], setting: str, where: str
) -> list[tuple[str, dict[str, Any]]]:
    """Return each ``[[setting]]`` table with its label for messages."""
    value = data.get(setting, [])
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise CodeTenetError(
            f"{where}: {setting} must be written as [[{setting}]] tables: for "
            f"each entry a [[{setting}]] line, then the entry's settings."
        )
    return [
        (f"{where}: [[{setting}]] entry {number}", entry)
        for number, entry in enumerate(value, start=1)
    ]


def _check_settings(
    entry: dict[str, Any], allowed: Sequence[str], what: str, label: str
) -> None:
    unknown = sorted(set(entry) - set(allowed))
    if not unknown:
        return
    hint = ""
    if set(unknown) & set(SETTINGS):
        hint = (
            " Settings for the whole file, such as base_branch, go above the "
            "first [[sources]] or [[exceptions]] line."
        )
    raise CodeTenetError(
        f"{label}: unknown setting(s) {', '.join(unknown)}. Remove or correct "
        f"them; the settings of {what} are {', '.join(allowed)}.{hint}"
    )


def _required_text(entry: dict[str, Any], key: str, label: str, example: str) -> str:
    value = entry.get(key)
    if value is None:
        raise CodeTenetError(
            f"{label}: {key} is missing. Add it, for example {key} = {example}."
        )
    if not isinstance(value, str) or not value.strip():
        raise CodeTenetError(
            f"{label}: {key} must be non-empty text, for example {key} = {example}."
        )
    return value


def _source(entry: dict[str, Any], label: str) -> Source:
    _check_settings(entry, SOURCE_SETTINGS, "a source", label)
    name = _required_text(entry, "name", label, '"company"')
    if not _NAME_RE.fullmatch(name):
        raise CodeTenetError(
            f'{label}: name "{name}" may hold only lowercase letters, digits and '
            "hyphens, and must start with a letter or digit, for example name = "
            '"billing-team".'
        )
    if name == REPOSITORY_LAYER:
        raise CodeTenetError(
            f'{label}: name "{REPOSITORY_LAYER}" is the name of the repository\'s '
            "own rules in .codetenet/rules/. Give the source another name."
        )
    git = _required_text(entry, "git", label, _GIT_EXAMPLE)
    if git.startswith("-"):
        raise CodeTenetError(
            f'{label}: git "{git}" can\'t start with "-". Write the rules '
            "repository's address, anything git clone accepts, or a folder path, "
            f"for example git = {_GIT_EXAMPLE}."
        )
    return Source(
        name=name,
        git=git,
        folder=_folder(entry.get("folder"), label),
        paths=_paths(entry, label),
    )


def _folder(value: object, label: str) -> str:
    """Return the rule set's folder as written, ``""`` for the root."""
    if value is None:
        return ""
    if not isinstance(value, str):
        problem = "must be text"
    else:
        problem = _folder_problem(value)
        if problem is None:
            return value
    raise CodeTenetError(
        f"{label}: folder {problem}. Write the rule set's folder relative to the "
        "rules repository's root, with forward slashes, for example folder = "
        '"teams/billing", or leave folder out for the root.'
    )


def _folder_problem(folder: str) -> str | None:
    if "\\" in folder:
        return f'"{folder}" has a backslash'
    if folder.startswith("/") or PureWindowsPath(folder).drive:
        return f'"{folder}" is an absolute path'
    if ".." in PurePosixPath(folder).parts:
        return f'"{folder}" has a ".." part'
    return None


def _paths(entry: dict[str, Any], label: str) -> tuple[str, ...]:
    value = entry.get("paths")
    if value is None:
        return ()
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item.strip() for item in value)
    ):
        raise CodeTenetError(
            f"{label}: paths must be a list of one or more globs, for example "
            'paths = ["services/billing/**"]. Leave paths out to cover the whole '
            "repository."
        )
    _check_globs(value, f"{label}: paths")
    return tuple(value)


def _check_globs(globs: Sequence[str], setting: str) -> None:
    for glob in globs:
        try:
            pathspec.GitIgnoreSpec.from_lines([glob])
        except (ValueError, re.error) as error:
            raise CodeTenetError(
                f'{setting}: "{glob}" is not a valid glob ({error}). Write it in '
                '.gitignore syntax, for example "src/generated/**".'
            ) from error


def _check_unique_names(sources: Sequence[Source], where: str) -> None:
    first: dict[str, int] = {}
    for number, source in enumerate(sources, start=1):
        if source.name in first:
            raise CodeTenetError(
                f"{where}: [[sources]] entries {first[source.name]} and {number} "
                f'both have name "{source.name}". Give each source its own name.'
            )
        first[source.name] = number


def _exception(entry: dict[str, Any], label: str) -> RuleException:
    _check_settings(entry, EXCEPTION_SETTINGS, "an exception", label)
    rule = _required_text(entry, "rule", label, '"naming/boolean-prefix"')
    action = _required_text(entry, "action", label, '"off"')
    if action not in EXCEPTION_ACTIONS:
        raise CodeTenetError(
            f'{label}: action "{action}" is unknown. Use action = "off" to stop '
            'checking the rule on the covered files, or action = "should" to '
            "report its findings there as should."
        )
    reason = _required_text(
        entry, "reason", label, '"Generated client code keeps the upstream names."'
    )
    return RuleException(
        rule=rule.strip(),
        action=action,
        reason=reason.strip(),
        paths=_paths(entry, label),
    )
