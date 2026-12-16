"""The repositories of a survey of several: ``codetenet survey --repo``.

A team's repositories are 2 to 5 local git repositories, each named with
``--repo PATH``, absolute or relative to the current folder. Each PATH must be
the root folder of a git repository. A repository is named by the last part of
its path, so two repositories with the same name are refused.

Each repository is surveyed as ``codetenet survey`` surveys one, and only
read: nothing is fetched and nothing is written inside it. One difference:
when a repository's config or shared rules can't be loaded (for example when
the copies don't match the lock), its survey leaves them out, lists its own
rules and says why, instead of stopping the survey of every repository. That
is a problem of the repository, to fix there.

With ``--rule-set DIR``, the rule set's accepted rules and its drafts are
listed too. The folder may not exist yet: the skill that drafts a rule set
creates it.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from codetenet.change import git
from codetenet.change.config import load_config
from codetenet.errors import CodeTenetError
from codetenet.proposing.accept import PROPOSED_DIR_PARTS
from codetenet.proposing.inventory import (
    ExistingRules,
    Survey,
    existing_rules,
    folder_rules,
    gather_survey,
)
from codetenet.proposing.sample import SamplePart, plan_parts
from codetenet.rules.loader import RULES_DIR_PARTS
from codetenet.rules.ruleset import MANIFEST_NAME, RULES_FOLDER

MIN_REPOSITORIES = 2
MAX_REPOSITORIES = 5
DRAFTS_FOLDER = PROPOSED_DIR_PARTS[-1]
"""A rule set's drafts are in this folder of it, next to ``rules/``."""

PASS_ROOTS = (
    "Pass the root folder of a local clone of each repository, absolute or "
    "relative to the current folder."
)


@dataclass(frozen=True)
class TeamRepository:
    """One surveyed repository, with its parts of the sample."""

    name: str
    """The last part of its path."""
    root: Path
    survey: Survey
    parts: tuple[SamplePart, ...]
    """Numbered across all the repositories of the survey."""
    config_problem: str | None = None
    """Why its config couldn't be read, so its ``exclude`` and shared rules
    were left out; or ``None``."""
    shared_problem: str | None = None
    """Why its shared rules couldn't be loaded, so they were left out; or
    ``None``."""


@dataclass(frozen=True)
class RuleSetRules:
    """The accepted rules and the drafts of the rule set ``--rule-set`` names."""

    folder: Path
    shown: str
    """The folder as ``survey.md`` names it: relative to the rules repository's
    root with forward slashes, or absolute when it is outside."""
    manifest: bool
    """Whether the folder holds ``codetenet-ruleset.toml``."""
    accepted: ExistingRules
    """The rules in ``rules/``; ``folder`` is ``None`` when it is missing."""
    drafts: ExistingRules
    """The drafts in ``proposed/``; ``folder`` is ``None`` when it is missing."""

    def inside(self, name: str) -> str:
        """Return how ``survey.md`` names the folder ``name`` of the rule set."""
        return name if self.shown == "." else f"{self.shown}/{name}"

    @property
    def broken(self) -> int:
        """The number of rule files and drafts that could not be read."""
        return len(self.accepted.broken) + len(self.drafts.broken)


def repository_roots(start: Path, paths: Sequence[Path]) -> list[Path]:
    """Return the root folders of the ``--repo`` paths, relative to ``start``.

    Raises ``CodeTenetError`` saying what to do when there are fewer than 2 or
    more than 5, when a path is not the root of a git repository, and when
    two repositories have the same name.
    """
    _check_count(len(paths))
    roots = [_repository_root(start, path) for path in paths]
    _check_names(roots)
    return roots


def rules_repository_root(start: Path) -> Path:
    """Return the root of the git repository of ``start``, the rules repository."""
    root, said = git.top_level(start)
    if root is None:
        raise CodeTenetError(
            f"The current folder {start} is not inside a git repository ({said}). "
            "codetenet survey --repo writes its run folder in the rules "
            "repository: run it inside the rules repository, or create one there "
            "with git init."
        )
    return root


def survey_repositories(roots: Sequence[Path]) -> list[TeamRepository]:
    """Survey each repository, and number the parts of the samples across all."""
    surveyed: list[TeamRepository] = []
    offset = 0
    for root in roots:
        repository = _survey_one(root)
        parts = tuple(
            replace(part, number=offset + part.number)
            for part in plan_parts(repository.survey.sample)
        )
        offset += len(parts)
        surveyed.append(replace(repository, parts=parts))
    return surveyed


def rule_set_rules(folder: Path, rules_root: Path) -> RuleSetRules:
    """Return the accepted rules and the drafts of the rule set in ``folder``.

    ``folder`` is absolute; it may not exist yet. Raises ``CodeTenetError``
    when it is a file.
    """
    if folder.exists() and not folder.is_dir():
        raise CodeTenetError(
            f"--rule-set: {folder} is a file, not a folder. Pass the rule set's "
            f"folder, the one that holds (or will hold) {MANIFEST_NAME} and the "
            f"{RULES_FOLDER}/ folder."
        )
    if folder.is_relative_to(rules_root):
        shown = folder.relative_to(rules_root).as_posix()
    else:
        shown = str(folder)
    return RuleSetRules(
        folder=folder,
        shown=shown,
        manifest=(folder / MANIFEST_NAME).is_file(),
        accepted=_rules_in(folder / RULES_FOLDER),
        drafts=_rules_in(folder / DRAFTS_FOLDER),
    )


def _rules_in(folder: Path) -> ExistingRules:
    if folder.is_dir():
        return folder_rules(folder)
    return ExistingRules(folder=None, rules=(), broken=())


def _check_count(count: int) -> None:
    if count < MIN_REPOSITORIES:
        raise CodeTenetError(
            f"A survey of several repositories needs {MIN_REPOSITORIES} to "
            f"{MAX_REPOSITORIES}, and {count} {'was' if count == 1 else 'were'} "
            "named. Name each with its own --repo PATH, for example "
            "codetenet survey --repo ../orders --repo ../billing. To survey one "
            "repository, run codetenet survey without --repo inside it."
        )
    if count > MAX_REPOSITORIES:
        raise CodeTenetError(
            f"A survey of several repositories reads at most {MAX_REPOSITORIES}, "
            f"and {count} were named. Leave out {count - MAX_REPOSITORIES}, so "
            f"that the {MAX_REPOSITORIES} that stand best for the team remain."
        )


def _repository_root(start: Path, path: Path) -> Path:
    folder = (start / path).resolve()
    if not folder.exists():
        raise CodeTenetError(f"--repo {path}: {folder} does not exist. {PASS_ROOTS}")
    if not folder.is_dir():
        raise CodeTenetError(f"--repo {path}: {folder} is a file. {PASS_ROOTS}")
    root, said = git.top_level(folder)
    if root is None:
        raise CodeTenetError(
            f"--repo {path}: {folder} is not a git repository ({said}). "
            f"{PASS_ROOTS} Clone a repository first if there is no local clone."
        )
    if not root.samefile(folder):
        raise CodeTenetError(
            f"--repo {path}: {folder} is not the root folder of a git repository: "
            f"it is inside {root}. Pass the root folder of each repository, the "
            f"one that holds .git, for example --repo {root}."
        )
    return folder


def _check_names(roots: Sequence[Path]) -> None:
    seen: dict[str, Path] = {}
    for root in roots:
        key = root.name.casefold()
        if key not in seen:
            seen[key] = root
        elif seen[key] == root:
            raise CodeTenetError(
                f"The repository {root} is named twice. Name each repository once, "
                "with one --repo PATH."
            )
        else:
            raise CodeTenetError(
                f"Two repositories have the same name, {root.name}: {seen[key]} "
                f"and {root}. A survey names each repository by the last part of "
                "its path, so rename the folder of one clone (or clone it again "
                "into a folder with another name) and try again."
            )


def _survey_one(root: Path) -> TeamRepository:
    """Survey the repository at ``root``; its config or shared rules may be left out."""
    try:
        exclude = load_config(root, root).exclude
    except CodeTenetError as error:
        survey = gather_survey(root, (), _own_rules(root))
        return TeamRepository(root.name, root, survey, (), config_problem=str(error))
    try:
        rules = existing_rules(root)
    except CodeTenetError as error:
        survey = gather_survey(root, exclude, _own_rules(root))
        return TeamRepository(root.name, root, survey, (), shared_problem=str(error))
    return TeamRepository(root.name, root, gather_survey(root, exclude, rules), ())


def _own_rules(root: Path) -> ExistingRules:
    """Return the repository's own rules, without the shared ones."""
    return _rules_in(root.joinpath(*RULES_DIR_PARTS))
