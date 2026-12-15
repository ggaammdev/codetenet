"""Load rule files from .codetenet/rules/.

A rule file is Markdown with a YAML header. The header holds the rule's ID,
title, severity, scope and optional regex pattern. The body holds the
statement, a ``## Why`` section, and ``## Don't`` and ``## Do`` sections with
fenced code examples. Every problem raises ``CodeTenetError`` with the file's
path relative to the repository root (relative to the rules folder when it is
not inside a git repository), with forward slashes.
"""

import re
from pathlib import Path
from typing import Any

import yaml

from codetenet.errors import CodeTenetError
from codetenet.model import SEVERITIES, CodeExample, Rule

RULES_DIR_PARTS = (".codetenet", "rules")
HEADER_FIELDS = ("id", "title", "severity", "languages", "paths", "exclude", "pattern")
LIST_FIELDS = ("languages", "paths", "exclude")
REQUIRED_SECTIONS = ("Why", "Don't", "Do")

_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*")
_HEADING_RE = re.compile(r" {0,3}##[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*")
_FENCE_RE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")


def locate_rules_dir(start: Path) -> Path | None:
    """Return the ``.codetenet/rules/`` folder found walking up from ``start``.

    The walk stops at the git root, the first folder that holds a ``.git`` entry.
    Returns ``None`` when there is no such folder.
    """
    return locate_folder(start, RULES_DIR_PARTS)


def locate_folder(start: Path, parts: tuple[str, ...]) -> Path | None:
    """Return the folder ``parts`` (such as ``.codetenet/rules``) found from ``start``.

    Walks up from ``start`` and stops at the git root, the first folder that
    holds a ``.git`` entry. Returns ``None`` when there is no such folder.
    """
    start = start.resolve()
    for folder in (start, *start.parents):
        candidate = folder.joinpath(*parts)
        if candidate.is_dir():
            return candidate
        if (folder / ".git").exists():
            break
    return None


def is_rule_id(text: str) -> bool:
    """Return whether ``text`` has the form of a rule ID, ``<namespace>/<slug>``."""
    return _ID_RE.fullmatch(text) is not None


def find_rules_dir(start: Path) -> Path:
    """Return the rules folder like ``locate_rules_dir``, or raise if there is none."""
    found = locate_rules_dir(start)
    if found is not None:
        return found
    raise no_rules_dir_error(start)


def no_rules_dir_error(start: Path) -> CodeTenetError:
    """Return the error for a missing rules folder, searched for from ``start``."""
    return CodeTenetError(
        f"No .codetenet/rules/ folder found from {start.resolve()} up to the git "
        "root. Create .codetenet/rules/ at the repository root and add rule files "
        "to it, or pass --rules-dir."
    )


def find_git_root(start: Path) -> Path | None:
    """Return the first folder from ``start`` upwards that holds a ``.git`` entry."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder
    return None


def rules_dir_prefix(rules_dir: Path) -> Path:
    """Return the rules folder's path relative to the git root, for messages.

    Outside a git repository this is ``Path()``, so paths in messages are
    relative to the rules folder itself.
    """
    resolved = rules_dir.resolve()
    root = find_git_root(resolved)
    return resolved.relative_to(root) if root is not None else Path()


def display_path(path: Path, rules_dir: Path, prefix: Path) -> str:
    """Return how messages name ``path``: ``prefix`` joined with its rules path."""
    return (prefix / path.relative_to(rules_dir)).as_posix()


def rule_files(rules_dir: Path) -> list[Path]:
    """Return every ``.md`` file under ``rules_dir``, sorted by relative path."""
    if not rules_dir.is_dir():
        raise CodeTenetError(
            f"The rules folder {rules_dir} does not exist. "
            "Create it or pass the right folder with --rules-dir."
        )
    files = [path for path in rules_dir.rglob("*.md") if path.is_file()]
    return sorted(files, key=lambda path: path.relative_to(rules_dir).as_posix())


def load_rules(rules_dir: Path) -> list[Rule]:
    """Load every rule file under ``rules_dir``, sorted by path.

    Raises ``CodeTenetError`` for the first broken file.
    """
    prefix = rules_dir_prefix(rules_dir)
    return [load_rule_file(path, rules_dir, prefix) for path in rule_files(rules_dir)]


def load_rule_file(path: Path, rules_dir: Path, prefix: Path | None = None) -> Rule:
    """Load one rule file. ``path`` must be inside ``rules_dir``.

    ``prefix`` is the rules folder's path in messages; by default
    ``rules_dir_prefix(rules_dir)``.
    """
    if prefix is None:
        prefix = rules_dir_prefix(rules_dir)
    relative = path.relative_to(rules_dir).with_suffix("")
    where = display_path(path, rules_dir, prefix)
    text = _read_text(path, where)
    header_text, body_lines = _split_header(text, where)
    header = _parse_header(header_text, where)
    rule_id = _check_id(header, relative.as_posix(), where)
    statement, sections = _split_sections(body_lines, where)
    return Rule(
        id=rule_id,
        title=_required_text(header, "title", where),
        severity=_check_severity(header, where),
        languages=_optional_list(header, "languages", where),
        paths=_optional_list(header, "paths", where),
        exclude=_optional_list(header, "exclude", where),
        pattern=_optional_pattern(header, where),
        statement=_check_statement(statement, where),
        why=_section_text(sections, "Why", where),
        dont_examples=_section_examples(sections, "Don't", where),
        do_examples=_section_examples(sections, "Do", where),
        source_path=path,
    )


def _read_text(path: Path, where: str) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise CodeTenetError(
            f"{where}: the file is not valid UTF-8. Save it as UTF-8. ({error})"
        ) from error
    except OSError as error:
        raise CodeTenetError(
            f"{where}: the file can't be read: {error.strerror or error}. "
            "Check that it exists and is readable."
        ) from error
    return text.removeprefix("\ufeff")


def _split_header(text: str, where: str) -> tuple[str, list[str]]:
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        raise CodeTenetError(
            f"{where}: the file must start with a YAML header between two '---' lines."
        )
    for index in range(1, len(lines)):
        if lines[index].rstrip() == "---":
            return "\n".join(lines[1:index]), lines[index + 1 :]
    raise CodeTenetError(
        f"{where}: the YAML header has no closing '---' line. Add one after the header."
    )


def _parse_header(header_text: str, where: str) -> dict[str, Any]:
    try:
        data = yaml.safe_load(header_text)
    except yaml.YAMLError as error:
        raise CodeTenetError(
            f"{where}: the YAML header can't be read: {_yaml_problem(error)}"
        ) from error
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise CodeTenetError(
            f"{where}: the YAML header must be a list of 'name: value' fields."
        )
    unknown = sorted(str(key) for key in data if key not in HEADER_FIELDS)
    if unknown:
        raise CodeTenetError(
            f"{where}: unknown header field(s) {', '.join(unknown)}. "
            f"Allowed fields: {', '.join(HEADER_FIELDS)}."
        )
    return data


def _yaml_problem(error: yaml.YAMLError) -> str:
    if isinstance(error, yaml.MarkedYAMLError) and error.problem_mark is not None:
        # The header starts on the file's second line; marks count from 0.
        return f"{error.problem} (line {error.problem_mark.line + 2})"
    return str(error)


def _required_text(header: dict[str, Any], name: str, where: str) -> str:
    value = header.get(name)
    if value is None:
        raise CodeTenetError(f"{where}: the header field '{name}' is missing. Add it.")
    if not isinstance(value, str) or not value.strip():
        raise CodeTenetError(
            f"{where}: the header field '{name}' must be non-empty text."
        )
    return value.strip()


def _check_id(header: dict[str, Any], expected: str, where: str) -> str:
    rule_id = _required_text(header, "id", where)
    if not is_rule_id(rule_id):
        raise CodeTenetError(
            f"{where}: the id '{rule_id}' is not of the form <namespace>/<slug> "
            "with lowercase letters, digits and hyphens."
        )
    if rule_id != expected:
        raise CodeTenetError(
            f"{where}: the id '{rule_id}' does not match the file's path. "
            f"Set the id to '{expected}' or move the file to '{rule_id}.md'."
        )
    return rule_id


def _check_severity(header: dict[str, Any], where: str) -> str:
    severity = header.get("severity")
    if severity is None:
        raise CodeTenetError(
            f"{where}: the header field 'severity' is missing. "
            f"Add it with one of: {', '.join(SEVERITIES)}."
        )
    if severity not in SEVERITIES:
        raise CodeTenetError(
            f"{where}: unknown severity '{severity}'. "
            f"Use one of: {', '.join(SEVERITIES)}."
        )
    return severity


def _optional_list(header: dict[str, Any], name: str, where: str) -> tuple[str, ...]:
    value = header.get(name)
    if value is None:
        return ()
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise CodeTenetError(
            f"{where}: the header field '{name}' must be a list of text values, "
            f'for example {name}: ["first", "second"].'
        )
    return tuple(item.strip() for item in value)


def _optional_pattern(header: dict[str, Any], where: str) -> str | None:
    pattern = header.get("pattern")
    if pattern is None:
        return None
    if not isinstance(pattern, str) or not pattern:
        raise CodeTenetError(
            f"{where}: the header field 'pattern' must be a non-empty regex in quotes, "
            "or be left out for an AI rule."
        )
    return pattern


def _check_statement(statement: str, where: str) -> str:
    if not statement:
        raise CodeTenetError(
            f"{where}: the rule statement is missing. "
            "Write it between the header and the first '##' heading."
        )
    return statement


def _section_key(heading: str) -> str:
    return heading.strip().replace("\u2019", "'").casefold()


def _fence_opening(line: str) -> str | None:
    match = _FENCE_RE.fullmatch(line)
    return match.group(1) if match else None


def _closes_fence(line: str, fence: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= len(fence) and set(stripped) == {fence[0]}


def _split_sections(lines: list[str], where: str) -> tuple[str, dict[str, list[str]]]:
    """Split the body into the statement and its ``##`` sections.

    Headings inside fenced code blocks don't count. Section keys are the
    casefolded heading names.
    """
    intro: list[str] = []
    sections: dict[str, list[str]] = {}
    required = {_section_key(name) for name in REQUIRED_SECTIONS}
    current = intro
    fence: str | None = None
    for line in lines:
        heading = None if fence else _HEADING_RE.fullmatch(line.rstrip())
        if heading:
            key = _section_key(heading.group(1))
            if key in sections and key in required:
                raise CodeTenetError(
                    f"{where}: the section '## {heading.group(1)}' appears twice. "
                    "Keep one."
                )
            current = sections[key] = []
            continue
        if fence is None:
            fence = _fence_opening(line)
        elif _closes_fence(line, fence):
            fence = None
        current.append(line)
    if fence is not None:
        raise CodeTenetError(
            f"{where}: a code block opened with {fence} is never closed. Close it."
        )
    return "\n".join(intro).strip(), sections


def _section_lines(sections: dict[str, list[str]], name: str, where: str) -> list[str]:
    lines = sections.get(_section_key(name))
    if lines is None:
        raise CodeTenetError(f"{where}: the section '## {name}' is missing. Add it.")
    return lines


def _section_text(sections: dict[str, list[str]], name: str, where: str) -> str:
    text = "\n".join(_section_lines(sections, name, where)).strip()
    if not text:
        raise CodeTenetError(f"{where}: the section '## {name}' is empty. Fill it in.")
    return text


def _section_examples(
    sections: dict[str, list[str]], name: str, where: str
) -> tuple[CodeExample, ...]:
    blocks = _code_blocks(_section_lines(sections, name, where))
    if not blocks:
        raise CodeTenetError(
            f"{where}: the section '## {name}' needs at least one fenced code block "
            "(```) with an example."
        )
    return blocks


def _code_blocks(lines: list[str]) -> tuple[CodeExample, ...]:
    """Return the fenced code blocks in ``lines``, with their language tags."""
    blocks: list[CodeExample] = []
    content: list[str] = []
    fence: str | None = None
    language = ""
    for line in lines:
        if fence is None:
            opening = _FENCE_RE.fullmatch(line)
            if opening:
                fence = opening.group(1)
                language = next(iter(opening.group(2).split()), "")
                content = []
        elif _closes_fence(line, fence):
            blocks.append(CodeExample(language=language, code="\n".join(content)))
            fence = None
        else:
            content.append(line)
    return tuple(blocks)
