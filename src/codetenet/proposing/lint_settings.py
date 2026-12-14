"""Find a repository's lint and format settings by file name.

Each settings file is listed with its tool and, where the file can be read
simply (TOML, JSON with comments, YAML, INI, or the module names of an XML
file), the rules or options it sets. JavaScript configs are listed by name
only, because CodeTenet never runs the checked code. A file that can't be read
is listed with the reason, so a broken file never looks like a missing one.
"""

import configparser
import json
import re
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

import yaml

from codetenet.change.files import read_lines

MAX_NAMES = 60
"""At most this many names (rules, modules, hooks) are listed per setting."""
MAX_INI_SECTIONS = 12

TS_STRICT_FLAGS: tuple[str, ...] = (
    "strict",
    "noImplicitAny",
    "strictNullChecks",
    "strictFunctionTypes",
    "strictBindCallApply",
    "strictPropertyInitialization",
    "noImplicitThis",
    "useUnknownInCatchVariables",
    "alwaysStrict",
    "noUnusedLocals",
    "noUnusedParameters",
    "noImplicitReturns",
    "noFallthroughCasesInSwitch",
    "noUncheckedIndexedAccess",
    "noImplicitOverride",
    "noPropertyAccessFromIndexSignature",
    "exactOptionalPropertyTypes",
)
PYTHON_INI_TOOLS = ("flake8", "pycodestyle", "pydocstyle", "isort", "mypy", "pylint")
FLAKE8_KEYS = (
    "select",
    "extend-select",
    "ignore",
    "extend-ignore",
    "max-line-length",
    "max-complexity",
)
RUFF_LIST_KEYS = ("select", "extend-select", "ignore", "extend-ignore")
RUFF_VALUE_KEYS = ("line-length", "target-version")
JAVASCRIPT_NOTE = "a JavaScript config: listed by name, its rules were not read"
NAME_ONLY_NOTE = "listed by name, its settings were not read"
CHECKSTYLE_WRAPPERS = frozenset({"Checker", "TreeWalker"})

_STRING = r'"(?:\\.|[^"\\])*"'
_COMMENT_RE = re.compile(rf"{_STRING}|//[^\n]*|/\*.*?\*/", re.DOTALL)
_TRAILING_COMMA_RE = re.compile(rf"{_STRING}|,(?=\s*[}}\]])")
_MODULE_RE = re.compile(r"<module\s+name\s*=\s*\"([^\"]+)\"")
_INI_TOOL_RE = re.compile(rf"({'|'.join(PYTHON_INI_TOOLS)})\b")

Reader = Callable[[str], list[str] | None]
"""Reads a settings file's text and returns its details, or ``None`` when the
file sets nothing for a lint or format tool (a ``package.json`` without
``eslintConfig``, for example)."""


@dataclass(frozen=True)
class SettingsFile:
    """A lint or format settings file and what it sets."""

    path: str
    """Relative to the repository root, with forward slashes."""
    tool: str
    details: tuple[str, ...]
    """Short lines such as ``select: E, F, I``."""


def find_settings(root: Path, paths: Iterable[str]) -> list[SettingsFile]:
    """Return the lint and format settings files among ``paths``, sorted by path.

    ``paths`` are relative to ``root``, with forward slashes.
    """
    found = []
    for path in sorted(paths):
        match = _settings_kind(PurePosixPath(path).name.lower())
        if match is None:
            continue
        tool, reader = match
        details = _details(root / path, reader)
        if details is not None:
            found.append(SettingsFile(path, tool, tuple(details)))
    return found


def _details(path: Path, reader: Reader) -> list[str] | None:
    text = "\n".join(read_lines(path))
    try:
        return reader(text)
    except (ValueError, yaml.YAMLError, configparser.Error) as error:
        problem = " ".join(str(error).split())
        return [f"could not be read: {problem}"]


def load_jsonc(text: str) -> object:
    """Parse JSON that may hold comments and trailing commas, as tsconfig does."""
    without_comments = _COMMENT_RE.sub(_keep_strings, text)
    return json.loads(_TRAILING_COMMA_RE.sub(_keep_strings, without_comments))


def _keep_strings(match: re.Match[str]) -> str:
    found = match.group()
    return found if found.startswith('"') else " "


def _mapping(value: object, what: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{what} is not a mapping")
    return value


def _names(value: object) -> str:
    items = [value] if isinstance(value, str) else list(_sequence(value))
    names = [str(item) for item in items]
    shown = ", ".join(names[:MAX_NAMES])
    hidden = len(names) - MAX_NAMES
    return f"{shown}, and {hidden} more" if hidden > 0 else shown


def _sequence(value: object) -> list:
    if not isinstance(value, list):
        raise ValueError(f"expected a list, found {json.dumps(value)}")
    return value


def _scalar(value: object) -> str:
    return json.dumps(value) if not isinstance(value, str) else value


def _javascript(_text: str) -> list[str]:
    return [JAVASCRIPT_NOTE]


def _name_only(_text: str) -> list[str]:
    return [NAME_ONLY_NOTE]


def _pyproject(text: str) -> list[str] | None:
    tool = _mapping(tomllib.loads(text).get("tool", {}), "[tool]")
    if not tool:
        return None
    details = [f"tool sections: {', '.join(sorted(tool))}"]
    if "ruff" in tool:
        details += [f"ruff {detail}" for detail in _ruff(tool["ruff"])]
    return details


def _ruff_toml(text: str) -> list[str]:
    return _ruff(tomllib.loads(text)) or ["default settings"]


def _ruff(settings: object) -> list[str]:
    ruff = _mapping(settings, "the ruff settings")
    lint = _mapping(ruff.get("lint", {}), "[lint]")
    details = [
        f"{key}: {_names(lint.get(key, ruff.get(key)))}"
        for key in RUFF_LIST_KEYS
        if key in lint or key in ruff
    ]
    details += [f"{key}: {ruff[key]}" for key in RUFF_VALUE_KEYS if key in ruff]
    return details


def _python_ini(text: str) -> list[str] | None:
    parser = configparser.ConfigParser(
        interpolation=None, strict=False, allow_no_value=True
    )
    parser.read_string(text)
    sections = [s for s in parser.sections() if _INI_TOOL_RE.match(s.lower())]
    if not sections:
        return None
    details = [f"sections: {', '.join(sections)}"]
    if parser.has_section("flake8"):
        flake8 = parser["flake8"]
        details += [
            f"flake8 {key}: {' '.join((flake8[key] or '').split())}"
            for key in FLAKE8_KEYS
            if key in flake8
        ]
    return details


def _pre_commit(text: str) -> list[str]:
    config = _mapping(yaml.safe_load(text) or {}, "the pre-commit config")
    hooks = [
        str(_mapping(hook, "a hook").get("id"))
        for repo in _sequence(config.get("repos", []))
        for hook in _sequence(_mapping(repo, "a repo").get("hooks", []))
    ]
    return [f"hooks: {_names(hooks)}"] if hooks else ["no hooks"]


def _json_or_yaml(text: str) -> object:
    if text.lstrip().startswith("{"):
        return load_jsonc(text)
    return yaml.safe_load(text) or {}


def _eslint_jsonc(text: str) -> list[str]:
    return _eslint(load_jsonc(text))


def _eslint_any(text: str) -> list[str]:
    return _eslint(_json_or_yaml(text))


def _eslint(settings: object) -> list[str]:
    config = _mapping(settings, "the ESLint config")
    details = [
        f"{key}: {_names(config[key])}"
        for key in ("extends", "plugins")
        if config.get(key)
    ]
    rules = _mapping(config.get("rules", {}), "rules")
    on = [name for name, setting in rules.items() if not _rule_is_off(setting)]
    off = [name for name, setting in rules.items() if _rule_is_off(setting)]
    details += [f"rules on: {_names(on)}"] if on else []
    details += [f"rules off: {_names(off)}"] if off else []
    overrides = config.get("overrides")
    if isinstance(overrides, list) and overrides:
        details.append(f"{len(overrides)} override block(s), not shown")
    return details or ["no rules set"]


def _rule_is_off(setting: object) -> bool:
    level = setting[0] if isinstance(setting, list) and setting else setting
    return level in ("off", 0, "0")


def _prettier_any(text: str) -> list[str]:
    return _prettier(_json_or_yaml(text))


def _prettier_toml(text: str) -> list[str]:
    return _prettier(tomllib.loads(text))


def _prettier(settings: object) -> list[str]:
    if isinstance(settings, str):
        return [f"shared config: {settings}"]
    config = _mapping(settings, "the Prettier config")
    options = [
        f"{key}={_scalar(value)}"
        for key, value in config.items()
        if not isinstance(value, dict | list)
    ]
    details = [f"options: {', '.join(options)}"] if options else []
    if config.get("overrides"):
        details.append("override blocks, not shown")
    return details or ["default options"]


def _package_json(text: str) -> list[str] | None:
    package = _mapping(json.loads(text), "package.json")
    details = []
    if "eslintConfig" in package:
        details += [f"eslintConfig {item}" for item in _eslint(package["eslintConfig"])]
    if "prettier" in package:
        details += [f"prettier {item}" for item in _prettier(package["prettier"])]
    return details or None


def _tsconfig(text: str) -> list[str]:
    config = _mapping(load_jsonc(text), "tsconfig")
    options = _mapping(config.get("compilerOptions", {}), "compilerOptions")
    details = [f"extends: {_names(config['extends'])}"] if "extends" in config else []
    flags = [
        f"{flag}={_scalar(options[flag])}"
        for flag in TS_STRICT_FLAGS
        if flag in options
    ]
    details.append(f"strict flags: {', '.join(flags)}" if flags else "no strict flags")
    return details


def _ini_pairs(text: str) -> list[str]:
    """Return the ``key=value`` settings of an EditorConfig-style file, per section."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for raw in text.split("\n"):
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            sections.append((line, []))
        elif line and line[0] not in "#;" and "=" in line:
            key, _, value = line.partition("=")
            sections[-1][1].append(f"{key.strip()}={value.strip()}")
    details = [f"{name} {_names(pairs)}".strip() for name, pairs in sections if pairs]
    hidden = len(details) - MAX_INI_SECTIONS
    more = [f"and {hidden} more section(s)"] if hidden > 0 else []
    return details[:MAX_INI_SECTIONS] + more or ["no settings"]


def _checkstyle(text: str) -> list[str]:
    modules = [
        name for name in _MODULE_RE.findall(text) if name not in CHECKSTYLE_WRAPPERS
    ]
    return [f"modules: {_names(modules)}"] if modules else ["no modules found"]


_KINDS: tuple[tuple[tuple[str, ...], str, Reader], ...] = (
    (("pyproject.toml",), "Python tools", _pyproject),
    (("ruff.toml", ".ruff.toml"), "ruff", _ruff_toml),
    ((".flake8", "setup.cfg", "tox.ini"), "Python tools", _python_ini),
    ((".pylintrc", "pylintrc"), "pylint", _name_only),
    (("mypy.ini", ".mypy.ini"), "mypy", _name_only),
    ((".pre-commit-config.yaml", ".pre-commit-config.yml"), "pre-commit", _pre_commit),
    ((".eslintrc", ".eslintrc.yaml", ".eslintrc.yml"), "ESLint", _eslint_any),
    ((".eslintrc.json",), "ESLint", _eslint_jsonc),
    ((".eslintrc.*", "eslint.config.*"), "ESLint", _javascript),
    (("package.json",), "package.json", _package_json),
    (
        (".prettierrc", ".prettierrc.json", ".prettierrc.yaml", ".prettierrc.yml"),
        "Prettier",
        _prettier_any,
    ),
    ((".prettierrc.toml",), "Prettier", _prettier_toml),
    ((".prettierrc.json5",), "Prettier", _name_only),
    ((".prettierrc.*", "prettier.config.*"), "Prettier", _javascript),
    (("tsconfig.json", "tsconfig.*.json", "jsconfig.json"), "TypeScript", _tsconfig),
    (("biome.json", "biome.jsonc"), "Biome", _name_only),
    ((".editorconfig",), "EditorConfig", _ini_pairs),
    (
        ("checkstyle*.xml", "*_checks.xml"),
        "Checkstyle",
        _checkstyle,
    ),
    ((".globalconfig",), ".NET analyzers", _ini_pairs),
)
"""File name patterns (lowercase), the tool and the reader. The first match wins."""


def _settings_kind(name: str) -> tuple[str, Reader] | None:
    for patterns, tool, reader in _KINDS:
        if any(fnmatchcase(name, pattern) for pattern in patterns):
            return tool, reader
    return None
