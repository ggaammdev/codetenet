"""The command line's arguments: the parser of every command.

Each command's parser sets ``command`` to the command's name, such as
``"rules accept"``; ``cli.py`` runs the function for that name. Printing and
exit codes stay in ``cli.py``.
"""

import argparse

from codetenet import __version__

type SubParsers = argparse._SubParsersAction[argparse.ArgumentParser]
RULES_DIR_HELP = "The rules folder. Default: .codetenet/rules/ found from here."


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with every sub-command registered."""
    parser = argparse.ArgumentParser(
        prog="codetenet",
        description="Check a change against your company's coding rules.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(title="commands", metavar="COMMAND")

    rules = commands.add_parser("rules", help="Work with rule files.")
    _add_rules_commands(rules.add_subparsers(title="rules commands", metavar="COMMAND"))
    check = _add_command(commands, "check", "Check the change with regex rules only.")
    _add_change_options(check)
    check.add_argument(
        "--explain",
        action="store_true",
        help="Show which rules apply to each changed file, without checking.",
    )
    prepare = _add_command(
        commands, "prepare", "Run regex rules and write AI batches to a run folder."
    )
    _add_change_options(prepare)
    verify = _add_command(
        commands, "verify", "Verify AI findings and print the final report."
    )
    verify.add_argument(
        "--run-dir",
        metavar="DIR",
        required=True,
        help="The run folder codetenet prepare printed.",
    )
    _add_json(verify)
    _add_survey_options(
        _add_command(commands, "survey", "Summarise the repository for rule proposals.")
    )
    return parser


def _add_command(
    subparsers: SubParsers, name: str, help_text: str, group: str = ""
) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(name, help=help_text)
    parser.set_defaults(command=f"{group} {name}".strip())
    return parser


def _add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Print JSON.")


def _add_change_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--base",
        metavar="REF",
        help="Compare with this branch or commit. Default: base_branch in "
        ".codetenet/config.toml, then origin/HEAD, main, master.",
    )
    parser.add_argument(
        "--paths",
        metavar="P",
        nargs="+",
        help="Check these files or folders in full instead of the change.",
    )
    parser.add_argument("--rules-dir", metavar="DIR", help=RULES_DIR_HELP)
    _add_json(parser)


def _add_survey_options(survey: argparse.ArgumentParser) -> None:
    survey.add_argument(
        "--repo",
        metavar="PATH",
        action="append",
        help="Survey this local repository instead, one of 2 to 5. Repeat it.",
    )
    survey.add_argument(
        "--rule-set",
        metavar="DIR",
        help="With --repo: also list this rule set's rules and drafts.",
    )
    _add_json(survey)


def _add_rules_commands(subparsers: SubParsers) -> None:
    lint = _add_command(subparsers, "lint", "Validate rule files.", "rules")
    list_ = _add_command(subparsers, "list", "List the rules.", "rules")
    _add_json(list_)
    for parser, action in ((lint, "Lint"), (list_, "List")):
        parser.add_argument("--rules-dir", metavar="DIR", help=RULES_DIR_HELP)
        parser.add_argument(
            "--rule-set",
            metavar="DIR",
            action="append",
            help=f"{action} the rule set in this folder of a rules repository "
            "instead. Can be repeated. Not with --rules-dir.",
        )
    _add_draft_commands(subparsers)
    _add_try_command(subparsers)
    _add_sync_command(subparsers)


def _add_draft_commands(subparsers: SubParsers) -> None:
    accept = _add_command(
        subparsers, "accept", "Move proposed rules to .codetenet/rules/.", "rules"
    )
    reject = _add_command(subparsers, "reject", "Delete proposed rules.", "rules")
    for parser, verb in ((accept, "Accept"), (reject, "Reject")):
        parser.add_argument(
            "rule_ids", metavar="RULE_ID", nargs="*", help="A draft's rule ID."
        )
        parser.add_argument("--all", action="store_true", help=f"{verb} every one.")
        parser.add_argument(
            "--rule-set",
            metavar="DIR",
            help="Work on the drafts in DIR/proposed/ of this rule set in a rules "
            "repository; accepted rules go to DIR/rules/.",
        )


def _add_try_command(subparsers: SubParsers) -> None:
    try_ = _add_command(
        subparsers,
        "try",
        "Count the lines the regex rules of a folder flag in whole repositories.",
        "rules",
    )
    try_.add_argument(
        "--rules-dir",
        metavar="DIR",
        required=True,
        help="The folder of the rules to try, for example .codetenet/proposed.",
    )
    try_.add_argument(
        "--repo",
        metavar="PATH",
        action="append",
        help="Try them on this local repository instead of the current one. "
        "Can be repeated.",
    )
    _add_json(try_)


def _add_sync_command(subparsers: SubParsers) -> None:
    sync = _add_command(
        subparsers,
        "sync",
        "Fetch the rule sets the config names into .codetenet/shared/.",
        "rules",
    )
    sync.add_argument(
        "--update",
        metavar="NAME",
        nargs="*",
        help="Move the named sources, or all, to their newest tag.",
    )
    sync.add_argument(
        "--pin",
        metavar="NAME=TAG",
        action="append",
        default=[],
        help="Move this source to this tag. Can be repeated.",
    )
    _add_json(sync)
