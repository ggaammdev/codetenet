"""Survey several repositories into one run folder: ``codetenet survey --repo``.

The run folder is ``.codetenet/.runs/<run-id>/`` in the git repository of the
current folder, the rules repository; nothing is written inside the surveyed
repositories. ``survey.md`` holds, in this order:

- a table of the repositories, each with its absolute path,
- a table of the sample's parts, each with its repository and that
  repository's absolute path,
- with ``--rule-set DIR``, the rule set's accepted rules and drafts,
- one section per repository, with what the survey of one repository holds:
  languages, folders, lint and format settings, guideline documents, existing
  rules (its own and shared ones) and its sample's parts.

The part files ``sample-NN.md`` are numbered across all the repositories; each
holds files of one repository and one language.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from codetenet.change.files import read_lines
from codetenet.change.runs import create_run_dir
from codetenet.proposing.inventory import ExistingRules
from codetenet.proposing.sample import SamplePart
from codetenet.proposing.sample_text import render_part
from codetenet.proposing.survey import (
    SURVEY_FILE,
    language_stats,
    parts_text,
    survey_sections,
)
from codetenet.proposing.team import (
    DRAFTS_FOLDER,
    RuleSetRules,
    TeamRepository,
    repository_roots,
    rule_set_rules,
    rules_repository_root,
    survey_repositories,
)
from codetenet.rules.ruleset import MANIFEST_NAME, RULES_FOLDER

TEAM_INTRO = (
    "A factual summary of {count} local repositories for proposing a shared "
    "rule set. Each repository has its own section below, and the paths in a "
    "section are relative to that repository's root. Read other files of a "
    "repository when a pattern needs confirming."
)


@dataclass(frozen=True)
class _Label:
    """How ``survey.md`` names the rules of one folder of a rule set."""

    none: str
    some: str
    note: str = ""


ACCEPTED = _Label("accepted rule", "accepted rule(s)")
DRAFTS = _Label("draft", "draft(s)", ", not active until accepted")


@dataclass(frozen=True)
class TeamSurveyRun:
    """What ``run_team_survey`` wrote, and the facts it reports."""

    run_dir: Path
    survey_file: Path
    repositories: tuple[TeamRepository, ...]
    rule_set: RuleSetRules | None

    @property
    def parts(self) -> tuple[SamplePart, ...]:
        """The parts of every repository's sample, in order."""
        return tuple(part for repo in self.repositories for part in repo.parts)


def run_team_survey(
    start: Path, paths: Sequence[Path], rule_set: Path | None
) -> TeamSurveyRun:
    """Survey the repositories at ``paths`` and write ``survey.md`` and the part
    files into a new run folder of the repository that holds ``start``.

    ``paths`` and ``rule_set`` are absolute or relative to ``start``.
    """
    roots = repository_roots(start, paths)
    rules_root = rules_repository_root(start)
    listed = None
    if rule_set is not None:
        listed = rule_set_rules((start / rule_set).resolve(), rules_root)
    repositories = tuple(survey_repositories(roots))
    total = sum(len(repository.parts) for repository in repositories)
    texts = {
        part.file_name: text
        for repository in repositories
        for part, text in _part_texts(repository, total)
    }
    run_dir = create_run_dir(rules_root)
    run = TeamSurveyRun(run_dir, run_dir / SURVEY_FILE, repositories, listed)
    _write(run.survey_file, render_team_survey(run))
    for name, text in texts.items():
        _write(run_dir / name, text)
    return run


def _part_texts(repository: TeamRepository, total: int) -> list[tuple[SamplePart, str]]:
    root = repository.root
    lines = {
        source.path: read_lines(root / source.path)
        for source in repository.survey.sample
    }
    whose = (repository.name, str(root))
    return [(part, render_part(part, total, lines, whose)) for part in repository.parts]


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def render_team_survey(run: TeamSurveyRun) -> str:
    """Return the Markdown text of ``survey.md`` for several repositories."""
    count = len(run.repositories)
    blocks = [
        f"# Survey of {count} repositories",
        TEAM_INTRO.format(count=count),
        "## Repositories",
        _repository_table(run.repositories),
        "## Sample parts",
        *_parts_overview(run),
    ]
    if run.rule_set is not None:
        blocks += rule_set_section(run.rule_set)
    for repository in run.repositories:
        blocks += [
            f"## Repository `{repository.name}`",
            f"Path: `{repository.root}`. Paths in this section are relative to it.",
            *_problem_blocks(repository),
            *survey_sections(repository.survey, repository.parts, "###"),
        ]
    return "\n\n".join(blocks) + "\n"


def _repository_table(repositories: Sequence[TeamRepository]) -> str:
    rows = [
        "| Repository | Path | Source files | Existing rules | Sample parts |",
        "|---|---|---|---:|---|",
    ]
    rows += [
        f"| `{repo.name}` | `{repo.root}` | {_languages_text(repo) or 'none'} | "
        f"{repo.survey.rules.count} | {_part_names(repo.parts)} |"
        for repo in repositories
    ]
    return "\n".join(rows)


def _parts_overview(run: TeamSurveyRun) -> list[str]:
    if not run.parts:
        return ["No repository has a source file with enough lines to sample."]
    about = (
        f"The sample is in {len(run.parts)} part file(s) next to this file. Each "
        "holds sampled files of one repository and one language, with line "
        "numbers; the paths in it are relative to that repository's root."
    )
    rows = [
        "| Part | Repository | Path | Language | Files | Lines |",
        "|---|---|---|---|---:|---:|",
    ]
    rows += [
        f"| `{part.file_name}` | `{repo.name}` | `{repo.root}` | {part.language} | "
        f"{len(part.files)} | {part.lines} |"
        for repo in run.repositories
        for part in repo.parts
    ]
    return [about, "\n".join(rows)]


def rule_set_section(rule_set: RuleSetRules) -> list[str]:
    """Return the blocks of the section on the rule set that ``--rule-set`` names."""
    blocks = [f"## Rule set `{rule_set.shown}`"]
    if not rule_set.folder.is_dir():
        return [
            *blocks,
            f"The folder `{rule_set.shown}/` does not exist yet, so the rule set "
            "has no manifest, no accepted rule and no draft.",
        ]
    manifest = rule_set.inside(MANIFEST_NAME)
    blocks.append(
        f"Its manifest `{manifest}` "
        + ("exists." if rule_set.manifest else "is missing; it may be empty.")
    )
    blocks += _listed(rule_set.accepted, rule_set.inside(RULES_FOLDER), ACCEPTED)
    blocks += _listed(rule_set.drafts, rule_set.inside(DRAFTS_FOLDER), DRAFTS)
    return blocks


def _listed(rules: ExistingRules, folder: str, label: _Label) -> list[str]:
    if rules.folder is None:
        return [f"No {label.none}: `{folder}/` does not exist."]
    count = len(rules.rules)
    if not count:
        blocks = [f"No {label.none} in `{folder}/`."]
    else:
        blocks = [f"{count} {label.some} in `{folder}/`{label.note}:"]
        blocks.append(
            "\n".join(
                f"- `{rule.id}`: {rule.title} ({rule.severity}, {rule.kind})"
                for rule in rules.rules
            )
        )
    if rules.broken:
        blocks.append(
            f"{len(rules.broken)} rule file(s) in `{folder}/` could not be read; "
            "`codetenet rules lint` lists every problem:"
        )
        blocks.append(
            "\n".join(
                f"- `{problem.file}`: {problem.reason}" for problem in rules.broken
            )
        )
    return blocks


def _problem_blocks(repository: TeamRepository) -> list[str]:
    if repository.config_problem is not None:
        about = (
            "Its `.codetenet/config.toml` could not be read, so this section "
            "ignores its `exclude` setting and leaves out its shared rules. "
            "That is for the repository's owners to fix there; CodeTenet said:"
        )
        problem = repository.config_problem
    elif repository.shared_problem is not None:
        about = (
            "Its shared rules could not be loaded, so this section leaves them "
            "out and lists its own rules only. That is for the repository's "
            "owners to fix there; CodeTenet said:"
        )
        problem = repository.shared_problem
    else:
        return []
    return [about, f"```text\n{problem}\n```"]


def team_summary_json(run: TeamSurveyRun) -> dict[str, object]:
    """Return the summary ``codetenet survey --repo ... --json`` prints."""
    return {
        "run_dir": str(run.run_dir),
        "survey_file": str(run.survey_file),
        "repositories": [_repository_json(repo) for repo in run.repositories],
        "sample_parts": [
            {
                "file": part.file_name,
                "path": str(run.run_dir / part.file_name),
                "repository": repo.name,
                "repository_path": str(repo.root),
                "language": part.language,
                "folders": list(part.folders),
                "files": len(part.files),
                "lines": part.lines,
            }
            for repo in run.repositories
            for part in repo.parts
        ],
        "rule_set": None if run.rule_set is None else _rule_set_json(run.rule_set),
    }


def _repository_json(repo: TeamRepository) -> dict[str, object]:
    survey = repo.survey
    return {
        "name": repo.name,
        "path": str(repo.root),
        "files": len(survey.files),
        "languages": language_stats(survey.sources),
        "settings_files": len(survey.settings),
        "guideline_docs": len(survey.guidelines),
        "rules": survey.rules.count,
        "broken_rule_files": len(survey.rules.broken),
        "config_problem": repo.config_problem,
        "shared_rules_problem": repo.shared_problem,
        "sample_files": len(survey.sample),
        "sample_parts": [part.file_name for part in repo.parts],
    }


def _rule_set_json(rule_set: RuleSetRules) -> dict[str, object]:
    return {
        "path": str(rule_set.folder),
        "manifest": rule_set.manifest,
        "accepted_rules": [rule.id for rule in rule_set.accepted.rules],
        "drafts": [rule.id for rule in rule_set.drafts.rules],
        "broken_rule_files": rule_set.broken,
    }


def team_summary_text(run: TeamSurveyRun) -> list[str]:
    """Return the short summary ``codetenet survey --repo ...`` prints, as lines."""
    lines = [
        f"Survey: {run.survey_file}",
        f"{len(run.repositories)} repositories; the sample is {parts_text(run.parts)}.",
    ]
    for repo in run.repositories:
        survey = repo.survey
        lines.append(
            f"- {repo.name} ({repo.root}): {len(survey.files)} file(s); source "
            f"files: {_languages_text(repo) or 'none'}; {len(survey.sample)} in "
            f"the sample, in {_part_names(repo.parts)}; {survey.rules.count} "
            "existing rule(s)."
        )
    if run.rule_set is not None:
        lines.append(_rule_set_text(run.rule_set))
    return lines + [line for repo in run.repositories for line in _warnings(repo)]


def _rule_set_text(rule_set: RuleSetRules) -> str:
    text = (
        f"Rule set {rule_set.shown}: {len(rule_set.accepted.rules)} accepted "
        f"rule(s), {len(rule_set.drafts.rules)} draft(s)"
    )
    if rule_set.broken:
        text += (
            f"; {rule_set.broken} rule file(s) could not be read, survey.md lists them"
        )
    if not rule_set.manifest:
        text += f"; no {rule_set.inside(MANIFEST_NAME)} yet"
    return text + "."


def _warnings(repo: TeamRepository) -> list[str]:
    lines = []
    if repo.config_problem is not None:
        lines.append(
            f"{repo.name}: its .codetenet/config.toml could not be read, so its "
            "exclude setting and shared rules are left out; survey.md says why."
        )
    if repo.shared_problem is not None:
        lines.append(
            f"{repo.name}: its shared rules could not be loaded, so they are left "
            "out; survey.md says why."
        )
    if repo.survey.rules.broken:
        lines.append(
            f"{repo.name}: {len(repo.survey.rules.broken)} rule file(s) could not "
            "be read; survey.md lists them."
        )
    return lines


def _languages_text(repo: TeamRepository) -> str:
    stats = language_stats(repo.survey.sources)
    return ", ".join(f"{lang} {s['files']}" for lang, s in stats.items())


def _part_names(parts: Sequence[SamplePart]) -> str:
    if not parts:
        return "no part file"
    if len(parts) == 1:
        return parts[0].file_name
    return f"{parts[0].file_name} to {parts[-1].file_name}"
