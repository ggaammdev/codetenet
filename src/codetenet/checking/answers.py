"""Read a run folder for ``codetenet verify``: its facts and the AI's answers.

``request.json`` and ``regex-findings.json`` were written by
``codetenet prepare``; each ``findings-NNN.json`` was written by an AI that
answered ``batch-NNN.md``. This module only reads and validates these files.
The AI's answers are returned as ``Answer`` objects, not as findings: only
``checking/verify.py`` turns an answer into a finding, after checking it.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from codetenet.checking.exceptions import LayerFacts, layer_facts_from_json
from codetenet.errors import CodeTenetError
from codetenet.model import ChangedFile, CodeExample, Finding

REQUEST_FILE = "request.json"
REQUEST_VERSION = 3

ANSWER_FIELDS: dict[str, type] = {
    "rule_id": str,
    "file": str,
    "line": int,
    "quote": str,
    "explanation": str,
}
"""The fields of one finding in a ``findings-NNN.json`` file, with their types."""

Ranges = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class PartFacts:
    """A file part of a batch: the rules it was checked against, the lines shown."""

    path: str
    rules: frozenset[str]
    shown: Ranges


@dataclass(frozen=True)
class BatchFacts:
    """One batch of a run, as ``request.json`` describes it."""

    number: int
    batch_file: str
    findings_file: str
    parts: tuple[PartFacts, ...]


@dataclass(frozen=True)
class RuleFacts:
    """The title, severity, Do examples and layer of a rule that applies to the
    change."""

    title: str
    severity: str
    do_examples: tuple[CodeExample, ...]
    source: str


@dataclass(frozen=True)
class RunFacts:
    """What ``codetenet prepare`` recorded about a run in ``request.json``.

    ``file_rules`` maps each changed file's path to the IDs of the rules,
    regex and AI, that apply to it. ``layers`` holds the sources and the
    recorded exceptions that affected the check.
    """

    run_dir: Path
    root: Path
    base: str | None
    merge_base: str | None
    files: Mapping[str, ChangedFile]
    file_rules: Mapping[str, frozenset[str]]
    rules: Mapping[str, RuleFacts]
    batches: tuple[BatchFacts, ...]
    regex_findings_file: str
    layers: LayerFacts


@dataclass(frozen=True)
class Answer:
    """One finding as the AI wrote it, not yet verified."""

    rule_id: str
    file: str
    line: int
    quote: str
    explanation: str


def _ranges(value: object) -> Ranges:
    return tuple((int(first), int(last)) for first, last in value)


def _changed_file(item: Mapping[str, object]) -> ChangedFile:
    language = item["language"]
    return ChangedFile(
        path=str(item["path"]),
        language=None if language is None else str(language),
        changed_lines=_ranges(item["changed_lines"]),
    )


def _example(item: Mapping[str, object]) -> CodeExample:
    return CodeExample(language=str(item["language"]), code=str(item["code"]))


def _rule_facts(item: Mapping[str, object]) -> RuleFacts:
    return RuleFacts(
        title=str(item["title"]),
        severity=str(item["severity"]),
        do_examples=tuple(_example(example) for example in item["do_examples"]),
        source=str(item["source"]),
    )


def _batch(item: Mapping[str, object]) -> BatchFacts:
    parts = tuple(
        PartFacts(
            path=str(part["path"]),
            rules=frozenset(str(rule) for rule in part["rules"]),
            shown=_ranges(part["shown_lines"]),
        )
        for part in item["files"]
    )
    return BatchFacts(
        number=int(item["number"]),
        batch_file=str(item["batch_file"]),
        findings_file=str(item["findings_file"]),
        parts=parts,
    )


def _read_json(path: Path, what: str) -> object:
    if not path.is_file():
        raise CodeTenetError(
            f"{path} is missing, so {what} can't be read. Pass the run folder that "
            "codetenet prepare printed, or run codetenet prepare again."
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise CodeTenetError(
            f"{path} is not valid JSON ({error}). Run codetenet prepare again."
        ) from error


def load_run(run_dir: Path) -> RunFacts:
    """Read ``request.json`` in ``run_dir``."""
    path = run_dir / REQUEST_FILE
    data = _read_json(path, "the run")
    if not isinstance(data, dict) or data.get("version") != REQUEST_VERSION:
        raise CodeTenetError(
            f"{path} is not a request file of this CodeTenet version. "
            "Run codetenet prepare again."
        )
    try:
        return RunFacts(
            run_dir=run_dir,
            root=Path(data["root"]),
            base=data["base"],
            merge_base=data["merge_base"],
            files={item["path"]: _changed_file(item) for item in data["files"]},
            file_rules={
                item["path"]: frozenset(str(rule) for rule in item["rules"])
                for item in data["files"]
            },
            rules={item["id"]: _rule_facts(item) for item in data["rules"]},
            batches=tuple(_batch(item) for item in data["batches"]),
            regex_findings_file=str(data["regex_findings_file"]),
            layers=layer_facts_from_json(data["sources"], data["exceptions"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CodeTenetError(
            f"{path} is incomplete or damaged ({error!r}). Run codetenet prepare again."
        ) from error


def load_regex_findings(run: RunFacts) -> list[Finding]:
    """Read the regex findings ``codetenet prepare`` saved, before exceptions.

    Every finding must be a regex finding: AI findings come only from the
    batches' answers, through verification.
    """
    path = run.run_dir / run.regex_findings_file
    data = _read_json(path, "the regex findings")
    try:
        return [_regex_finding(item) for item in data]
    except (KeyError, TypeError, ValueError) as error:
        raise CodeTenetError(
            f"{path} is incomplete or damaged ({error!r}). Run codetenet prepare again."
        ) from error


def _regex_finding(item: Mapping[str, object]) -> Finding:
    if item["source"] != "regex":
        raise ValueError(f"a finding from {item['source']!r}, not from a regex rule")
    fix = item["suggested_fix"]
    return Finding(
        rule_id=str(item["rule_id"]),
        title=str(item["title"]),
        severity=str(item["severity"]),
        source="regex",
        file=str(item["file"]),
        line=int(item["line"]),
        quote=str(item["quote"]),
        suggested_fix=None if fix is None else _example(fix),
        rule_source=str(item["rule_source"]),
    )


def load_answers(run: RunFacts, batch: BatchFacts) -> list[Answer]:
    """Read and validate the AI's answer to ``batch``.

    A missing answer file, invalid JSON or a finding in another format is an
    error that names the batch, so a skipped batch never looks like a clean
    result.
    """
    path = run.run_dir / batch.findings_file
    if not path.is_file():
        raise CodeTenetError(
            f"{batch.batch_file} has no answer: {batch.findings_file} is missing "
            f"in {run.run_dir}. Answer every batch (write [] when nothing breaks "
            "a rule), then run codetenet verify again."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise _format_error(batch, f"it is not valid JSON ({error})") from error
    if not isinstance(data, list):
        raise _format_error(batch, "it is not a JSON list")
    return [_answer(batch, number, item) for number, item in enumerate(data, 1)]


def _answer(batch: BatchFacts, number: int, item: object) -> Answer:
    if not isinstance(item, dict):
        raise _format_error(batch, f"finding {number} is not a JSON object")
    for name, kind in ANSWER_FIELDS.items():
        value = item.get(name)
        # bool is a subclass of int, but true is not a line number.
        if not isinstance(value, kind) or isinstance(value, bool):
            raise _format_error(
                batch, f'finding {number} has no {kind.__name__} "{name}"'
            )
    return Answer(**{name: item[name] for name in ANSWER_FIELDS})


def _format_error(batch: BatchFacts, problem: str) -> CodeTenetError:
    return CodeTenetError(
        f"{batch.findings_file}, the answer to {batch.batch_file}, is not in the "
        f"answer format: {problem}. Answer the batch again in the format its "
        '"Answer format" section shows, then run codetenet verify again.'
    )
