"""Accept or reject proposed rules: ``codetenet rules accept`` and ``rules reject``.

Proposed rules are drafts in ``.codetenet/proposed/``, laid out like
``.codetenet/rules/``: a rule's ID is its path under the folder without
``.md``. Checks never read them. Accepting rules lints them and moves each to
the same path under ``.codetenet/rules/``; rejecting rules deletes their files.
Either command changes nothing unless every rule it names can be handled.

Because a rule's ID is its path, a proposed rule has the ID of an existing
rule exactly when its destination file already exists. Refusing to overwrite
an existing rule is therefore also the check for duplicate IDs across the two
folders. A draft with the ID of a shared rule is refused too: the shared
rules are loaded as for a check.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from codetenet.errors import CodeTenetError
from codetenet.rules.layers import SharedRules, load_shared_rules
from codetenet.rules.lint import lint_files
from codetenet.rules.loader import (
    RULES_DIR_PARTS,
    is_rule_id,
    locate_folder,
    rule_files,
    rules_dir_prefix,
)

PROPOSED_DIR_PARTS = (".codetenet", "proposed")

LIST_PROPOSED = "codetenet rules list --rules-dir .codetenet/proposed"
ACCEPT_FAILED = (
    "Nothing was accepted. Fix these problems, or reject a draft with "
    "codetenet rules reject <rule-id>, then run codetenet rules accept again:"
)
REJECT_FAILED = (
    "Nothing was rejected. Correct these rule IDs, then run codetenet rules "
    "reject again:"
)


@dataclass(frozen=True)
class HandledRule:
    """A proposed rule that was accepted or rejected."""

    rule_id: str
    file: str
    """Where an accepted rule is now, or the rejected rule's deleted file.

    Relative to the repository root, with forward slashes.
    """


def find_proposed_dir(start: Path) -> Path:
    """Return the ``.codetenet/proposed/`` folder found walking up from ``start``."""
    found = locate_folder(start, PROPOSED_DIR_PARTS)
    if found is None:
        raise CodeTenetError(
            f"No .codetenet/proposed/ folder found from {start.resolve()} up to the "
            "git root, so there are no proposed rules. Run /codetenet:propose-rules "
            "in Claude Code to draft some, or run this command inside the "
            "repository that holds them."
        )
    return found


def accept_rules(start: Path, rule_ids: Sequence[str] | None) -> list[HandledRule]:
    """Lint the proposed rules ``rule_ids`` and move them to ``.codetenet/rules/``.

    ``None`` accepts every proposed rule. Raises ``CodeTenetError`` listing
    every problem, and moves nothing, when a named rule doesn't exist, a rule
    fails lint, or a rule with the same ID already exists.
    """
    proposed = find_proposed_dir(start)
    rules_dir = proposed.parent / RULES_DIR_PARTS[-1]
    paths, problems = _selected_files(proposed, rule_ids)
    problems += [
        f"{problem.file}: {problem.reason}" for problem in lint_files(paths, proposed)
    ]
    problems += _already_accepted(paths, proposed, rules_dir)
    problems += _shared_ids(paths, proposed, load_shared_rules(start))
    if problems:
        raise CodeTenetError(_problems_message(ACCEPT_FAILED, problems))
    accepted = []
    for path in paths:
        destination = rules_dir / path.relative_to(proposed)
        destination.parent.mkdir(parents=True, exist_ok=True)
        path.rename(destination)
        _remove_empty_folder(path.parent, proposed)
        accepted.append(
            HandledRule(_rule_id(path, proposed), _shown(destination, proposed))
        )
    return accepted


def reject_rules(start: Path, rule_ids: Sequence[str]) -> list[HandledRule]:
    """Delete the proposed rules ``rule_ids`` from ``.codetenet/proposed/``.

    Raises ``CodeTenetError``, and deletes nothing, when a named rule doesn't
    exist. A draft that fails lint can be rejected.
    """
    proposed = find_proposed_dir(start)
    paths, problems = _selected_files(proposed, rule_ids)
    if problems:
        raise CodeTenetError(_problems_message(REJECT_FAILED, problems))
    rejected = []
    for path in paths:
        path.unlink()
        _remove_empty_folder(path.parent, proposed)
        rejected.append(HandledRule(_rule_id(path, proposed), _shown(path, proposed)))
    return rejected


def _selected_files(
    proposed: Path, rule_ids: Sequence[str] | None
) -> tuple[list[Path], list[str]]:
    """Return the files of ``rule_ids`` (all when ``None``) and the problems found."""
    if rule_ids is None:
        paths = rule_files(proposed)
        if paths:
            return paths, []
        return [], [
            f"{_shown(proposed, proposed)} holds no proposed rules. Draft some "
            "with /codetenet:propose-rules in Claude Code."
        ]
    paths, problems = [], []
    for rule_id in dict.fromkeys(rule_ids):
        path = proposed / f"{rule_id}.md"
        if not is_rule_id(rule_id):
            problems.append(
                f"'{rule_id}' is not a rule ID. A rule ID looks like "
                "<namespace>/<slug>, for example python/no-print."
            )
        elif not path.is_file():
            problems.append(
                f"there is no proposed rule '{rule_id}': "
                f"{_shown(path, proposed)} does not exist. "
                f"See the proposed rules with {LIST_PROPOSED}."
            )
        else:
            paths.append(path)
    return paths, problems


def _already_accepted(
    paths: Sequence[Path], proposed: Path, rules_dir: Path
) -> list[str]:
    problems = []
    for path in paths:
        destination = rules_dir / path.relative_to(proposed)
        if destination.exists():
            problems.append(
                f"{_shown(path, proposed)}: a rule with the id "
                f"'{_rule_id(path, proposed)}' already exists in "
                f"{_shown(destination, proposed)}. Give the draft another id and "
                "move its file to match, or reject it."
            )
    return problems


def _shared_ids(
    paths: Sequence[Path], proposed: Path, shared: SharedRules
) -> list[str]:
    files = dict(shared.files)
    sources = {rule.id: rule.source for rule in shared.rules}
    problems = []
    for path in paths:
        rule_id = _rule_id(path, proposed)
        if rule_id in files:
            problems.append(
                f"{_shown(path, proposed)}: the shared rule {files[rule_id]} of the "
                f"source \"{sources[rule_id]}\" has the id '{rule_id}'. A "
                "repository's own rule can't have the ID of a shared rule: give the "
                "draft another id and move its file to match, or reject it."
            )
    return problems


def _problems_message(intro: str, problems: Sequence[str]) -> str:
    return "\n".join([intro, *(f"  - {problem}" for problem in problems)])


def _rule_id(path: Path, proposed: Path) -> str:
    return path.relative_to(proposed).with_suffix("").as_posix()


def _shown(path: Path, proposed: Path) -> str:
    """Return ``path``, which lies under ``.codetenet/``, as messages show it.

    Relative to the git root, with forward slashes, as ``rules lint`` shows
    paths; outside a git repository, relative to the folder that holds
    ``.codetenet/``.
    """
    holder = proposed.parent.parent
    return (_holder_prefix(proposed) / path.relative_to(holder)).as_posix()


def _holder_prefix(proposed: Path) -> Path:
    """Return the path of the folder that holds ``.codetenet/``, from the git root."""
    prefix = rules_dir_prefix(proposed)
    return prefix.parent.parent if prefix.parts else prefix


def _remove_empty_folder(folder: Path, top: Path) -> None:
    """Remove ``folder`` when it is empty, unless it is ``top`` itself."""
    if folder != top and not any(folder.iterdir()):
        folder.rmdir()
