"""Accept or reject proposed rules: ``codetenet rules accept`` and ``rules reject``.

Proposed rules are drafts in ``.codetenet/proposed/``, laid out like
``.codetenet/rules/``: a rule's ID is its path under the folder without
``.md``. Checks never read them. Accepting rules lints them and moves each to
the same path under ``.codetenet/rules/``; rejecting rules deletes their files.
Either command changes nothing unless every rule it names can be handled.

With ``--rule-set DIR`` the drafts are in ``DIR/proposed/`` of a rule set in a
rules repository, and accepted rules go to ``DIR/rules/``. The folder must
hold the rule set's manifest, ``codetenet-ruleset.toml``.

Because a rule's ID is its path, a proposed rule has the ID of an existing
rule exactly when its destination file already exists. Refusing to overwrite
an existing rule is therefore also the check for duplicate IDs across the two
folders. In a code repository, a draft with the ID of a shared rule is refused
too: the shared rules are loaded as for a check.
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
from codetenet.rules.ruleset import (
    MANIFEST_NAME,
    RULES_FOLDER,
    check_engine_version,
    read_manifest,
    rule_set_prefix,
)

PROPOSED_DIR_PARTS = (".codetenet", "proposed")
DRAFTS_FOLDER = PROPOSED_DIR_PARTS[-1]
"""A rule set's drafts are in this folder of it, next to ``rules/``."""

LIST_PROPOSED = "codetenet rules list --rules-dir .codetenet/proposed"
ACCEPT_FAILED = (
    "Nothing was accepted. Fix these problems, or reject a draft with "
    "codetenet rules reject{option} <rule-id>, then run codetenet rules "
    "accept{option} again:"
)
REJECT_FAILED = (
    "Nothing was rejected. Correct these rule IDs, then run codetenet rules "
    "reject{option} again:"
)


@dataclass(frozen=True)
class HandledRule:
    """A proposed rule that was accepted or rejected."""

    rule_id: str
    file: str
    """Where an accepted rule is now, or the rejected rule's deleted file.

    Relative to the repository root, with forward slashes.
    """


@dataclass(frozen=True)
class DraftPlace:
    """Where drafts wait, where accepted rules go, and how messages name them."""

    proposed: Path
    rules_dir: Path
    holder: Path
    """The folder whose paths messages show: the one that holds
    ``.codetenet/``, or the rule set's folder."""
    prefix: Path
    """``holder``'s path from the git root, for messages."""
    option: str = ""
    """`` --rule-set DIR`` for the commands that messages suggest, or nothing."""
    draft_hint: str = "Draft some with codetenet:propose-rules in Claude Code or Codex."

    def shown(self, path: Path) -> str:
        """Return ``path``, which lies under ``holder``, as messages show it."""
        return (self.prefix / path.relative_to(self.holder)).as_posix()


def find_proposed_dir(start: Path) -> Path:
    """Return the ``.codetenet/proposed/`` folder found walking up from ``start``."""
    found = locate_folder(start, PROPOSED_DIR_PARTS)
    if found is None:
        raise CodeTenetError(
            f"No .codetenet/proposed/ folder found from {start.resolve()} up to the "
            "git root, so there are no proposed rules. Run codetenet:propose-rules "
            "in Claude Code or Codex to draft some, or run this command inside the "
            "repository that holds them."
        )
    return found


def accept_rules(
    start: Path, rule_ids: Sequence[str] | None, rule_set: Path | None = None
) -> list[HandledRule]:
    """Lint the proposed rules ``rule_ids`` and move them to the rules folder.

    ``None`` accepts every proposed rule. Without ``rule_set`` the drafts are
    in ``.codetenet/proposed/`` found from ``start``; with it, in the rule
    set's ``proposed/`` folder. Raises ``CodeTenetError`` listing every
    problem, and moves nothing, when a named rule doesn't exist, a rule fails
    lint, or a rule with the same ID already exists.
    """
    place = _draft_place(start, rule_set)
    paths, problems = _selected_files(place, rule_ids)
    problems += [
        f"{problem.file}: {problem.reason}"
        for problem in lint_files(paths, place.proposed)
    ]
    problems += _already_accepted(paths, place)
    if rule_set is None:
        problems += _shared_ids(paths, place, load_shared_rules(start))
    if problems:
        message = ACCEPT_FAILED.format(option=place.option)
        raise CodeTenetError(_problems_message(message, problems))
    accepted = []
    for path in paths:
        destination = place.rules_dir / path.relative_to(place.proposed)
        destination.parent.mkdir(parents=True, exist_ok=True)
        path.rename(destination)
        _remove_empty_folder(path.parent, place.proposed)
        accepted.append(
            HandledRule(_rule_id(path, place.proposed), place.shown(destination))
        )
    return accepted


def reject_rules(
    start: Path, rule_ids: Sequence[str] | None, rule_set: Path | None = None
) -> list[HandledRule]:
    """Delete the proposed rules ``rule_ids``; ``None`` deletes every one.

    The drafts are found as ``accept_rules`` finds them. Raises
    ``CodeTenetError``, and deletes nothing, when a named rule doesn't exist.
    A draft that fails lint can be rejected.
    """
    place = _draft_place(start, rule_set)
    paths, problems = _selected_files(place, rule_ids)
    if problems:
        message = REJECT_FAILED.format(option=place.option)
        raise CodeTenetError(_problems_message(message, problems))
    rejected = []
    for path in paths:
        path.unlink()
        _remove_empty_folder(path.parent, place.proposed)
        rejected.append(HandledRule(_rule_id(path, place.proposed), place.shown(path)))
    return rejected


def _draft_place(start: Path, rule_set: Path | None) -> DraftPlace:
    if rule_set is not None:
        return _rule_set_place(rule_set)
    proposed = find_proposed_dir(start)
    holder = proposed.parent.parent
    return DraftPlace(
        proposed=proposed,
        rules_dir=proposed.parent / RULES_DIR_PARTS[-1],
        holder=holder,
        prefix=_holder_prefix(proposed),
    )


def _rule_set_place(folder: Path) -> DraftPlace:
    """Return the drafts of the rule set in ``folder``, which must have a manifest.

    Raises ``CodeTenetError`` when the folder or its manifest is missing, the
    manifest is invalid or needs a newer CodeTenet, or there is no
    ``proposed/`` folder.
    """
    given = folder.as_posix()
    if not folder.is_dir():
        raise CodeTenetError(
            f"--rule-set {given}: the folder does not exist. Pass the rule set's "
            f"folder, the one that holds {MANIFEST_NAME}, {DRAFTS_FOLDER}/ and "
            f"{RULES_FOLDER}/."
        )
    prefix = rule_set_prefix(folder)
    manifest = read_manifest(folder, prefix)
    check_engine_version(manifest, (prefix / MANIFEST_NAME).as_posix())
    place = DraftPlace(
        proposed=folder / DRAFTS_FOLDER,
        rules_dir=folder / RULES_FOLDER,
        holder=folder,
        prefix=prefix,
        option=f" --rule-set {given}",
        draft_hint=(
            f"Draft some with codetenet:add-rule --rule-set {given} or "
            f"codetenet:propose-rules --rule-set {given} --repo PATH --repo PATH "
            "in Claude Code or Codex."
        ),
    )
    if not place.proposed.is_dir():
        raise CodeTenetError(
            f"{place.shown(place.proposed)}/ does not exist, so the rule set has no "
            f"drafts. {place.draft_hint}"
        )
    return place


def _selected_files(
    place: DraftPlace, rule_ids: Sequence[str] | None
) -> tuple[list[Path], list[str]]:
    """Return the files of ``rule_ids`` (all when ``None``) and the problems found."""
    proposed = place.proposed
    if rule_ids is None:
        paths = rule_files(proposed)
        if paths:
            return paths, []
        return [], [
            f"{place.shown(proposed)} holds no proposed rules. {place.draft_hint}"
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
                f"{place.shown(path)} does not exist. "
                f"See the proposed rules with {_list_command(place)}."
            )
        else:
            paths.append(path)
    return paths, problems


def _list_command(place: DraftPlace) -> str:
    if not place.option:
        return LIST_PROPOSED
    return f"codetenet rules list --rules-dir {place.shown(place.proposed)}"


def _already_accepted(paths: Sequence[Path], place: DraftPlace) -> list[str]:
    problems = []
    for path in paths:
        destination = place.rules_dir / path.relative_to(place.proposed)
        if destination.exists():
            problems.append(
                f"{place.shown(path)}: a rule with the id "
                f"'{_rule_id(path, place.proposed)}' already exists in "
                f"{place.shown(destination)}. Give the draft another id and "
                "move its file to match, or reject it."
            )
    return problems


def _shared_ids(
    paths: Sequence[Path], place: DraftPlace, shared: SharedRules
) -> list[str]:
    files = dict(shared.files)
    sources = {rule.id: rule.source for rule in shared.rules}
    problems = []
    for path in paths:
        rule_id = _rule_id(path, place.proposed)
        if rule_id in files:
            problems.append(
                f"{place.shown(path)}: the shared rule {files[rule_id]} of the "
                f"source \"{sources[rule_id]}\" has the id '{rule_id}'. A "
                "repository's own rule can't have the ID of a shared rule: give the "
                "draft another id and move its file to match, or reject it."
            )
    return problems


def _problems_message(intro: str, problems: Sequence[str]) -> str:
    return "\n".join([intro, *(f"  - {problem}" for problem in problems)])


def _rule_id(path: Path, proposed: Path) -> str:
    return path.relative_to(proposed).with_suffix("").as_posix()


def _holder_prefix(proposed: Path) -> Path:
    """Return the path of the folder that holds ``.codetenet/``, from the git root.

    Paths in messages are relative to the git root, with forward slashes, as
    ``rules lint`` shows paths; outside a git repository, relative to the
    folder that holds ``.codetenet/``.
    """
    prefix = rules_dir_prefix(proposed)
    return prefix.parent.parent if prefix.parts else prefix


def _remove_empty_folder(folder: Path, top: Path) -> None:
    """Remove ``folder`` when it is empty, unless it is ``top`` itself."""
    if folder != top and not any(folder.iterdir()):
        folder.rmdir()
