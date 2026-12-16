"""Summarise a repository for rule proposals: ``codetenet survey``.

``codetenet survey`` writes ``survey.md`` into a new run folder under
``.codetenet/.runs/``: a compact, factual picture of the repository that a
model reads to propose rules. It holds, in this order:

- the files and lines per language,
- the folder tree two levels deep,
- the lint and format settings found, with what they set where that is simple
  to read,
- the guideline documents,
- the IDs and titles of the existing rules, and the rule files that could not
  be read; then the shared rules with their source, when the config names
  rule sets,
- the sample of source files (see ``proposing/sample.py``): what it holds and
  the list of its parts.

Each part of the sample is written, with line numbers, to its own file next
to ``survey.md`` (``sample-01.md`` and on), so that ``survey.md`` stays short
and each part can be read on its own. The same repository always gives the
same files.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from codetenet.change.files import read_lines
from codetenet.change.runs import create_run_dir
from codetenet.proposing.inventory import ExistingRules, Survey, survey_repository
from codetenet.proposing.sample import SamplePart, SourceFile, plan_parts
from codetenet.proposing.sample_text import render_part, sample_section

SURVEY_FILE = "survey.md"
MAX_TOP_FOLDERS = 30
MAX_SUBFOLDERS = 12
MAX_SETTINGS_FILES = 40
MAX_OTHER_EXTENSIONS = 8

INTRO = (
    "A factual summary of this repository for proposing coding rules. Paths are "
    "relative to the repository root. Read other files when a pattern needs "
    "confirming."
)


@dataclass(frozen=True)
class SurveyRun:
    """What ``run_survey`` wrote: the run folder, ``survey.md``, its facts and
    the parts of the sample, each in its own file in the run folder."""

    run_dir: Path
    survey_file: Path
    survey: Survey
    parts: tuple[SamplePart, ...]


def run_survey(start: Path) -> SurveyRun:
    """Survey the repository that holds ``start`` and write ``survey.md`` and
    the sample's part files."""
    survey = survey_repository(start)
    parts = tuple(plan_parts(survey.sample))
    lines = {
        source.path: read_lines(survey.root / source.path) for source in survey.sample
    }
    run_dir = create_run_dir(survey.root)
    survey_file = run_dir / SURVEY_FILE
    _write(survey_file, render_survey(survey, parts))
    for part in parts:
        _write(run_dir / part.file_name, render_part(part, len(parts), lines))
    return SurveyRun(
        run_dir=run_dir, survey_file=survey_file, survey=survey, parts=parts
    )


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def render_survey(survey: Survey, parts: Sequence[SamplePart]) -> str:
    """Return the Markdown text of ``survey.md``, with ``parts`` the sample's parts."""
    sections = [
        f"# Repository survey: {survey.root.name}",
        INTRO,
        *survey_sections(survey, parts),
    ]
    return "\n\n".join(sections) + "\n"


def survey_sections(
    survey: Survey, parts: Sequence[SamplePart], heading: str = "##"
) -> list[str]:
    """Return the blocks of the survey's sections, each heading starting with
    ``heading``: languages, folders, settings, guidelines, rules and sample."""
    return [
        f"{heading} Languages",
        *_languages(survey),
        f"{heading} Folders",
        *_folders(survey),
        f"{heading} Lint and format settings",
        *_settings(survey),
        f"{heading} Guideline documents",
        *_guidelines(survey),
        f"{heading} Existing rules",
        *_rules(survey.rules),
        f"{heading} Sample files",
        *sample_section(survey.sources, parts),
    ]


def language_stats(sources: Sequence[SourceFile]) -> dict[str, dict[str, int]]:
    """Return the number of files and lines per language, by language name."""
    stats: dict[str, dict[str, int]] = {}
    for source in sorted(sources, key=lambda source: source.language):
        entry = stats.setdefault(source.language, {"files": 0, "lines": 0})
        entry["files"] += 1
        entry["lines"] += source.lines
    return stats


def _counts(counter: Counter[str], limit: int | None = None) -> str:
    ranked = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    shown = ", ".join(f"{name} {count}" for name, count in ranked[:limit])
    hidden = len(ranked) - len(ranked[:limit])
    return f"{shown}, and {hidden} more" if hidden else shown


def _languages(survey: Survey) -> list[str]:
    stats = language_stats(survey.sources)
    if stats:
        rows = ["| Language | Files | Lines |", "|---|---:|---:|"]
        rows += [
            f"| {lang} | {s['files']} | {s['lines']} |" for lang, s in stats.items()
        ]
        blocks = ["\n".join(rows)]
    else:
        blocks = ["No Python, TypeScript, JavaScript or Java files."]
    source_paths = {source.path for source in survey.sources}
    others = Counter(
        PurePosixPath(path).suffix.lower() or "(no extension)"
        for path in survey.files
        if path not in source_paths
    )
    if others:
        total = sum(others.values())
        blocks.append(
            f"Other files: {total} ({_counts(others, MAX_OTHER_EXTENSIONS)})."
        )
    return blocks


@dataclass
class _Folder:
    files: int = 0
    languages: Counter[str] = field(default_factory=Counter)
    folders: dict[str, "_Folder"] = field(default_factory=dict)

    def add(self, language: str | None) -> None:
        self.files += 1
        if language is not None:
            self.languages[language] += 1

    def text(self) -> str:
        languages = f" ({_counts(self.languages)})" if self.languages else ""
        return f"{self.files} file(s){languages}"


def _folders(survey: Survey) -> list[str]:
    languages = {source.path: source.language for source in survey.sources}
    tree = _Folder()
    at_root = _Folder()
    for path in survey.files:
        folders = path.split("/")[:-1]
        node = tree if folders else at_root
        node.add(languages.get(path))
        for name in folders[:2]:
            node = node.folders.setdefault(name, _Folder())
            node.add(languages.get(path))
    lines = _folder_lines(tree.folders, MAX_TOP_FOLDERS, "")
    if at_root.files:
        lines.append(f"- files at the root: {at_root.text()}")
    if not lines:
        return ["No files."]
    about = (
        "Two levels deep, with the number of files and of source files per language."
    )
    return [about, "\n".join(lines)]


def _folder_lines(folders: dict[str, _Folder], limit: int, indent: str) -> list[str]:
    ranked = sorted(folders, key=lambda name: (-folders[name].files, name))
    lines = []
    for name in sorted(ranked[:limit]):
        folder = folders[name]
        lines.append(f"{indent}- `{name}/`: {folder.text()}")
        lines += _folder_lines(folder.folders, MAX_SUBFOLDERS, indent + "  ")
    hidden = ranked[limit:]
    if hidden:
        files = sum(folders[name].files for name in hidden)
        lines.append(f"{indent}- and {len(hidden)} more folder(s) with {files} file(s)")
    return lines


def _settings(survey: Survey) -> list[str]:
    if not survey.settings:
        return ["None found."]
    lines = [
        f"- `{settings.path}` ({settings.tool}): {'; '.join(settings.details)}"
        for settings in survey.settings[:MAX_SETTINGS_FILES]
    ]
    hidden = len(survey.settings) - MAX_SETTINGS_FILES
    if hidden > 0:
        lines.append(f"- and {hidden} more settings file(s)")
    return ["\n".join(lines)]


def _guidelines(survey: Survey) -> list[str]:
    if not survey.guidelines:
        return ["None found."]
    return [
        "\n".join(f"- `{doc.path}` ({doc.lines} lines)" for doc in survey.guidelines)
    ]


def _rules(existing: ExistingRules) -> list[str]:
    blocks = _own_rules(existing)
    if existing.shared:
        blocks.append(
            f"{len(existing.shared)} shared rule(s) in `.codetenet/shared/`, from "
            "the rule sets that `.codetenet/config.toml` names. A rule of this "
            "repository can't have the ID of one of them:"
        )
        blocks.append(
            "\n".join(
                f"- `{rule.id}`: {rule.title} ({rule.severity}, {rule.kind}; "
                f"source `{rule.source}`)"
                for rule in existing.shared
            )
        )
    return blocks


def _own_rules(existing: ExistingRules) -> list[str]:
    if existing.folder is None:
        return ["No `.codetenet/rules/` folder."]
    count = len(existing.rules)
    blocks = [f"{count} rule(s) in `{existing.folder}/`" + (":" if count else ".")]
    if existing.rules:
        blocks.append(
            "\n".join(
                f"- `{rule.id}`: {rule.title} ({rule.severity}, {rule.kind})"
                for rule in existing.rules
            )
        )
    if existing.broken:
        blocks.append(
            f"{len(existing.broken)} rule file(s) could not be read; "
            "`codetenet rules lint` lists every problem:"
        )
        blocks.append(
            "\n".join(
                f"- `{problem.file}`: {problem.reason}" for problem in existing.broken
            )
        )
    return blocks


def survey_summary_json(run: SurveyRun) -> dict[str, object]:
    """Return the short summary ``codetenet survey --json`` prints."""
    survey = run.survey
    return {
        "run_dir": str(run.run_dir),
        "survey_file": str(run.survey_file),
        "files": len(survey.files),
        "languages": language_stats(survey.sources),
        "settings_files": len(survey.settings),
        "guideline_docs": len(survey.guidelines),
        "rules": survey.rules.count,
        "broken_rule_files": len(survey.rules.broken),
        "sample_files": len(survey.sample),
        "sample_parts": [
            {
                "file": part.file_name,
                "path": str(run.run_dir / part.file_name),
                "language": part.language,
                "folders": list(part.folders),
                "files": len(part.files),
                "lines": part.lines,
            }
            for part in run.parts
        ],
    }


def survey_summary_text(run: SurveyRun) -> list[str]:
    """Return the short summary ``codetenet survey`` prints, as lines."""
    survey = run.survey
    stats = language_stats(survey.sources)
    languages = ", ".join(f"{lang} {s['files']}" for lang, s in stats.items())
    lines = [
        f"Survey: {run.survey_file}",
        f"{len(survey.files)} file(s); source files: {languages or 'none'}; "
        f"{len(survey.sample)} in the sample, {parts_text(run.parts)}.",
        f"{len(survey.settings)} lint or format settings file(s), "
        f"{len(survey.guidelines)} guideline document(s), "
        f"{survey.rules.count} existing rule(s).",
    ]
    if survey.rules.broken:
        lines.append(
            f"{len(survey.rules.broken)} rule file(s) could not be read. Run "
            "codetenet rules lint to see why, and fix them."
        )
    return lines


def parts_text(parts: Sequence[SamplePart]) -> str:
    """Return where the sample is, such as ``in 2 part file(s) next to it (...)``."""
    if not parts:
        return "in no part file"
    names = parts[0].file_name
    if len(parts) > 1:
        names += f" to {parts[-1].file_name}"
    return f"in {len(parts)} part file(s) next to it ({names})"
