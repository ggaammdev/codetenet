"""Write a run folder with the regex findings and the AI batches.

``codetenet prepare`` runs the regex rules on the change and writes, into a
new run folder under ``.codetenet/.runs/``:

- ``regex-findings.json``: the regex findings, before allowed exceptions
  (``codetenet verify`` applies them to all findings at once),
- ``batch-NNN.md``: one per batch of changed files and AI rules, answered in
  ``findings-NNN.json`` next to it,
- ``request.json``: the run's facts (base, merge base, files, rules with
  their Do examples and layers, batches, and the sources and the recorded
  exceptions that affected the check), which ``codetenet verify`` reads to
  check every AI finding, to give it a suggested fix, and to apply and list
  the recorded exceptions without reading the config again.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.change.runs import create_run_dir
from codetenet.checking.batch_file import render_batch
from codetenet.checking.batches import (
    CONTEXT_LINES,
    MAX_BATCH_LINES,
    MAX_BATCH_RULES,
    WHOLE_FILE_MAX_LINES,
    plan_batches,
)
from codetenet.checking.exceptions import (
    LayerFacts,
    exceptions_json,
    layer_facts,
    sources_json,
)
from codetenet.checking.regex_check import regex_findings, regex_rule_ids
from codetenet.checking.report import example_json, finding_json
from codetenet.checking.suppress import apply_allowed_exceptions
from codetenet.model import Batch, Change, Finding, Rule
from codetenet.rules.layers import Layers
from codetenet.rules.select import Selection

REQUEST_FILE = "request.json"
REGEX_FINDINGS_FILE = "regex-findings.json"
REQUEST_VERSION = 3


@dataclass(frozen=True)
class PreparedRun:
    """What ``prepare_run`` wrote: the run folder, its facts and its batches.

    ``regex_findings`` are the regex findings before recorded and allowed
    exceptions, and ``regex_allowed`` counts those that allow comments
    silence. ``layers`` holds the sources and the recorded exceptions that
    affected the check, for regex and AI rules.
    """

    run_dir: Path
    change: Change
    selection: Selection
    batches: tuple[Batch, ...]
    regex_findings: tuple[Finding, ...]
    regex_allowed: int
    layers: LayerFacts


def prepare_run(
    change: Change,
    selection: Selection,
    layers: Layers | None = None,
    now: datetime | None = None,
) -> PreparedRun:
    """Run the regex rules, plan the AI batches and write a new run folder.

    ``layers`` gives the sources and the recorded exceptions; ``None`` with
    ``--rules-dir``.
    """
    moment = now or datetime.now(UTC)
    lines = {
        file_rules.file.path: read_lines(change.root / file_rules.file.path)
        for file_rules in selection.files
        if _ai_rules(file_rules.rules)
    }
    batches = plan_batches(
        ((fr.file, _ai_rules(fr.rules)) for fr in selection.files),
        {path: len(file_lines) for path, file_lines in lines.items()},
    )
    findings = regex_findings(change.root, selection.files)
    suppression = apply_allowed_exceptions(
        change.root, regex_rule_ids(selection.files), findings
    )
    allowed = len(findings) - len(suppression.findings)
    run_dir = create_run_dir(change.root, moment)
    run = PreparedRun(
        run_dir=run_dir,
        change=change,
        selection=selection,
        batches=tuple(batches),
        regex_findings=tuple(findings),
        regex_allowed=allowed,
        layers=layer_facts(layers, selection),
    )
    _write_json(run_dir / REGEX_FINDINGS_FILE, [finding_json(f) for f in findings])
    for batch in batches:
        _write_text(run_dir / batch.batch_file, render_batch(batch, lines))
    _write_json(run_dir / REQUEST_FILE, request_json(run, moment))
    return run


def _ai_rules(rules: Sequence[Rule]) -> tuple[Rule, ...]:
    return tuple(rule for rule in rules if rule.kind == "ai")


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_json(path: Path, data: object) -> None:
    _write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _ranges_json(ranges: Sequence[tuple[int, int]]) -> list[list[int]]:
    return [[first, last] for first, last in ranges]


def _applying_rules(selection: Selection) -> list[Rule]:
    unique = {rule.id: rule for fr in selection.files for rule in fr.rules}
    return [unique[rule_id] for rule_id in sorted(unique)]


def request_json(run: PreparedRun, created: datetime) -> dict[str, object]:
    """Return the run's ``request.json`` content.

    For each batch it lists the batch and findings files, the rules, and each
    file part with the rules it is checked against and the lines it shows.
    Each changed file lists its changed lines and the rules that apply to it.
    Each rule lists its Do examples in full, for the findings' suggested fixes,
    and its layer. ``sources`` and ``exceptions`` are what the report shows of
    the rule sets and the recorded exceptions.
    """
    change = run.change
    return {
        "version": REQUEST_VERSION,
        "run_id": run.run_dir.name,
        "created": created.astimezone(UTC).isoformat(timespec="seconds"),
        "root": change.root.as_posix(),
        "base": change.base,
        "merge_base": change.merge_base,
        "limits": {
            "max_batch_lines": MAX_BATCH_LINES,
            "max_batch_rules": MAX_BATCH_RULES,
            "whole_file_max_lines": WHOLE_FILE_MAX_LINES,
            "context_lines": CONTEXT_LINES,
        },
        "regex_findings_file": REGEX_FINDINGS_FILE,
        "sources": sources_json(run.layers),
        "exceptions": exceptions_json(run.layers),
        "files": [
            {
                "path": fr.file.path,
                "language": fr.file.language,
                "changed_lines": _ranges_json(fr.file.changed_lines),
                "rules": [rule.id for rule in fr.rules],
            }
            for fr in run.selection.files
        ],
        "rules": [
            {
                "id": rule.id,
                "title": rule.title,
                "severity": rule.severity,
                "kind": rule.kind,
                "source": rule.source,
                "do_examples": [example_json(example) for example in rule.do_examples],
            }
            for rule in _applying_rules(run.selection)
        ],
        "batches": [_batch_json(batch) for batch in run.batches],
    }


def _batch_json(batch: Batch) -> dict[str, object]:
    return {
        "number": batch.number,
        "batch_file": batch.batch_file,
        "findings_file": batch.findings_file,
        "code_lines": batch.code_lines,
        "rules": [rule.id for rule in batch.rules],
        "files": [
            {
                "path": part.file.path,
                "rules": [rule.id for rule in part.rules],
                "whole": part.whole,
                "shown_lines": _ranges_json(part.shown),
            }
            for part in batch.parts
        ],
    }


def summary_json(run: PreparedRun) -> dict[str, object]:
    """Return the short summary ``codetenet prepare --json`` prints."""
    ai_rules = {rule.id for batch in run.batches for rule in batch.rules}
    regex_rules = {
        rule.id for rule in _applying_rules(run.selection) if rule.kind == "regex"
    }
    return {
        "run_dir": str(run.run_dir),
        "base": run.change.base,
        "merge_base": run.change.merge_base,
        "files": len(run.change.files),
        "files_with_ai_rules": len(
            {part.file.path for batch in run.batches for part in batch.parts}
        ),
        "regex_rules": len(regex_rules),
        "regex_findings": len(run.regex_findings) - run.regex_allowed,
        "regex_allowed": run.regex_allowed,
        "ai_rules": len(ai_rules),
        "batches": [
            {
                "batch_file": batch.batch_file,
                "findings_file": batch.findings_file,
                "files": len(batch.parts),
                "rules": len(batch.rules),
                "code_lines": batch.code_lines,
            }
            for batch in run.batches
        ],
    }


def summary_text(run: PreparedRun) -> list[str]:
    """Return the short summary ``codetenet prepare`` prints, as lines."""
    summary = summary_json(run)
    lines = [
        f"Run folder: {run.run_dir}",
        f"{summary['files']} changed file(s). Regex: {summary['regex_findings']} "
        f"finding(s) from {summary['regex_rules']} rule(s), "
        f"{summary['regex_allowed']} silenced by allow comments.",
    ]
    if not run.batches:
        lines.append("No AI rule applies to this change, so no batch was written.")
        return lines
    lines.append(
        f"AI: {len(run.batches)} batch(es) with {summary['ai_rules']} rule(s) on "
        f"{summary['files_with_ai_rules']} file(s). Answer each batch-NNN.md in "
        "the findings-NNN.json it names, then run codetenet verify --run-dir "
        "with the run folder."
    )
    lines += [
        f"  {batch.batch_file}: {len(batch.parts)} file part(s), "
        f"{len(batch.rules)} rule(s), {batch.code_lines} code line(s)"
        for batch in run.batches
    ]
    return lines
