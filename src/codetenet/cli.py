"""Command line: argument parsing, printing and exit codes."""

import argparse
import io
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from codetenet import __version__
from codetenet.change.files import find_change
from codetenet.checking.explain import ai_rules_note, explain_json, explain_lines
from codetenet.checking.prepare import prepare_run, summary_json, summary_text
from codetenet.checking.regex_check import regex_report
from codetenet.checking.report import Report, report_json, report_text
from codetenet.checking.verify import verify_run
from codetenet.errors import CodeTenetError
from codetenet.model import Change, Rule
from codetenet.proposing.accept import HandledRule, accept_rules, reject_rules
from codetenet.proposing.survey import (
    run_survey,
    survey_summary_json,
    survey_summary_text,
)
from codetenet.proposing.team_survey import (
    run_team_survey,
    team_summary_json,
    team_summary_text,
)
from codetenet.rules.layers import Layers, lint_layers, load_layers
from codetenet.rules.lint import Problem, lint_rules
from codetenet.rules.listing import list_lines, rules_json
from codetenet.rules.loader import load_rules, no_rules_dir_error, rule_files
from codetenet.rules.ruleset import lint_rule_sets
from codetenet.rules.select import Selection, select_rules
from codetenet.rules.sync import sync_options, sync_rule_sets
from codetenet.rules.sync_report import sync_json, sync_lines

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_USAGE = 2

NO_RULES_MESSAGE = """\
No .codetenet/rules/ folder found, so there is nothing to check yet.
To get started, run /codetenet:propose-rules in Claude Code to draft rules from
this repository, or write your own: see docs/rule-format.md."""


def _layers() -> Layers:
    """Load the rules of every layer, or raise when there are none."""
    layers = load_layers(Path.cwd())
    if layers is None:
        raise no_rules_dir_error(Path.cwd())
    return layers


def _rules_lint(args: argparse.Namespace) -> int:
    if args.rule_set:
        if args.rules_dir is not None:
            raise CodeTenetError(
                "Pass --rules-dir or --rule-set, not both: --rules-dir lints one "
                "rules folder, --rule-set lints rule sets in a rules repository."
            )
        lint = lint_rule_sets([Path(folder) for folder in args.rule_set])
        return _print_lint(
            lint.problems,
            f"{lint.rule_count} rules in {lint.set_count} rule set(s), no problems.",
        )
    if args.rules_dir is None:
        lint = lint_layers(Path.cwd())
        return _print_lint(lint.problems, lint.clean_text)
    rules_dir = Path(args.rules_dir)
    problems = lint_rules(rules_dir)
    return _print_lint(problems, f"{len(rule_files(rules_dir))} rules, no problems.")


def _print_lint(problems: Sequence[Problem], clean: str) -> int:
    for problem in problems:
        print(f"{problem.file}: {problem.reason}")
    if problems:
        print(f"{len(problems)} problem(s) found.", file=sys.stderr)
        return EXIT_USAGE
    print(clean)
    return EXIT_OK


def _rules_list(args: argparse.Namespace) -> int:
    if args.rules_dir is None:
        layers = _layers()
        rules_dir, rules, shared = layers.rules_dir, list(layers.rules), layers.shared
        exceptions = layers.exceptions
    else:
        rules_dir = Path(args.rules_dir)
        rules, shared, exceptions = load_rules(rules_dir), False, ()
    if args.json:
        print(json.dumps(rules_json(rules, exceptions), indent=2))
    elif not rules:
        print(f"No rules in {rules_dir}.")
    else:
        print("\n".join(list_lines(rules, shared, exceptions)))
    return EXIT_OK


def _rules_accept(args: argparse.Namespace) -> int:
    if args.all == bool(args.rule_ids):
        raise CodeTenetError(
            "Name the proposed rules to accept, for example "
            "codetenet rules accept python/no-print, or pass --all to accept "
            "every one, but not both."
        )
    accepted = accept_rules(Path.cwd(), None if args.all else args.rule_ids)
    _print_handled("Accepted", "moved to", accepted)
    return EXIT_OK


def _rules_reject(args: argparse.Namespace) -> int:
    _print_handled("Rejected", "deleted", reject_rules(Path.cwd(), args.rule_ids))
    return EXIT_OK


def _rules_sync(args: argparse.Namespace) -> int:
    result = sync_rule_sets(Path.cwd(), sync_options(args.update, args.pin))
    if args.json:
        print(json.dumps(sync_json(result), indent=2))
    else:
        print("\n".join(sync_lines(result)))
    return EXIT_OK


def _print_handled(outcome: str, action: str, handled: list[HandledRule]) -> None:
    for rule in handled:
        print(f"{outcome} {rule.rule_id}: {action} {rule.file}")
    print(f"{outcome} {len(handled)} rule(s).")


def _load_check(
    args: argparse.Namespace,
) -> tuple[Change, list[Rule], Selection, Layers | None] | None:
    """Find the change and the rules, and select the rules for each file.

    Returns ``None`` when no rules folder is given or found. The layers are
    ``None`` with ``--rules-dir``.
    """
    paths = [Path(path) for path in args.paths] if args.paths else None
    change = find_change(Path.cwd(), base=args.base, paths=paths)
    if args.rules_dir is not None:
        rules = load_rules(Path(args.rules_dir))
        return change, rules, select_rules(rules, change.files), None
    layers = load_layers(Path.cwd())
    if layers is None:
        return None
    rules = list(layers.rules)
    selection = select_rules(rules, change.files, layers.sources, layers.exceptions)
    return change, rules, selection, layers


def _check(args: argparse.Namespace) -> int:
    loaded = _load_check(args)
    if loaded is None:
        print(NO_RULES_MESSAGE)
        return EXIT_OK
    change, rules, selection, layers = loaded
    if args.explain:
        if args.json:
            print(json.dumps(explain_json(change, selection), indent=2))
        else:
            print("\n".join(explain_lines(change, rules, selection)))
        return EXIT_OK
    report = regex_report(change, selection, layers)
    _print_report(report, args.json)
    if not args.json:
        note = ai_rules_note(selection)
        if note:
            print(note)
    return EXIT_VIOLATIONS if report.has_must else EXIT_OK


def _print_report(report: Report, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report_json(report), indent=2))
    else:
        print("\n".join(report_text(report)))


def _prepare(args: argparse.Namespace) -> int:
    loaded = _load_check(args)
    if loaded is None:
        print(NO_RULES_MESSAGE)
        return EXIT_OK
    change, _rules, selection, layers = loaded
    run = prepare_run(change, selection, layers)
    if args.json:
        print(json.dumps(summary_json(run), indent=2))
    else:
        print("\n".join(summary_text(run)))
    return EXIT_OK


def _verify(args: argparse.Namespace) -> int:
    report = verify_run(Path(args.run_dir))
    _print_report(report, args.json)
    return EXIT_VIOLATIONS if report.has_must else EXIT_OK


def _survey(args: argparse.Namespace) -> int:
    if args.repo is not None or args.rule_set is not None:
        rule_set = None if args.rule_set is None else Path(args.rule_set)
        paths = [Path(path) for path in args.repo or []]
        team = run_team_survey(Path.cwd(), paths, rule_set)
        summary, lines = team_summary_json(team), team_summary_text(team)
    else:
        run = run_survey(Path.cwd())
        summary, lines = survey_summary_json(run), survey_summary_text(run)
    print(json.dumps(summary, indent=2) if args.json else "\n".join(lines))
    return EXIT_OK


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
    parser.add_argument(
        "--rules-dir",
        metavar="DIR",
        help="The rules folder. Default: .codetenet/rules/ found from here.",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON.")


def _add_check_options(parser: argparse.ArgumentParser) -> None:
    _add_change_options(parser)
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Show which rules apply to each changed file, without checking.",
    )


def _add_command(
    subparsers: "argparse._SubParsersAction[argparse.ArgumentParser]",
    name: str,
    help_text: str,
    func: Callable[[argparse.Namespace], int],
) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(name, help=help_text)
    parser.set_defaults(func=func)
    return parser


def _add_rules_commands(
    subparsers: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    lint = _add_command(subparsers, "lint", "Validate rule files.", _rules_lint)
    list_ = _add_command(subparsers, "list", "List the rules.", _rules_list)
    list_.add_argument("--json", action="store_true", help="Print JSON.")
    for parser in (lint, list_):
        parser.add_argument(
            "--rules-dir",
            metavar="DIR",
            help="The rules folder. Default: .codetenet/rules/ found from here.",
        )
    lint.add_argument(
        "--rule-set",
        metavar="DIR",
        action="append",
        help="Lint the rule set in this folder of a rules repository instead. "
        "Can be repeated. Not with --rules-dir.",
    )
    accept = _add_command(
        subparsers, "accept", "Move proposed rules to .codetenet/rules/.", _rules_accept
    )
    reject = _add_command(subparsers, "reject", "Delete proposed rules.", _rules_reject)
    for parser, nargs in ((accept, "*"), (reject, "+")):
        parser.add_argument(
            "rule_ids", metavar="RULE_ID", nargs=nargs, help="A rule's ID."
        )
    accept.add_argument("--all", action="store_true", help="Accept every one.")
    sync = _add_command(
        subparsers,
        "sync",
        "Fetch the rule sets the config names into .codetenet/shared/.",
        _rules_sync,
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
    sync.add_argument("--json", action="store_true", help="Print JSON.")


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
    check = _add_command(
        commands, "check", "Check the change with regex rules only.", _check
    )
    _add_check_options(check)
    prepare = _add_command(
        commands,
        "prepare",
        "Run regex rules and write AI batches to a run folder.",
        _prepare,
    )
    _add_change_options(prepare)
    verify = _add_command(
        commands, "verify", "Verify AI findings and print the final report.", _verify
    )
    verify.add_argument(
        "--run-dir",
        metavar="DIR",
        required=True,
        help="The run folder codetenet prepare printed.",
    )
    verify.add_argument("--json", action="store_true", help="Print JSON.")
    survey = _add_command(
        commands, "survey", "Summarise the repository for rule proposals.", _survey
    )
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
    survey.add_argument("--json", action="store_true", help="Print JSON.")
    return parser


def _write_utf8() -> None:
    """Print UTF-8 everywhere. On Windows, piped output would otherwise use
    the ANSI code page and fail on characters it lacks."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code."""
    _write_utf8()
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    try:
        return func(args)
    except CodeTenetError as error:
        print(f"codetenet: {error}", file=sys.stderr)
        return EXIT_USAGE
    except OSError as error:
        # Exit code 1 is reserved for must violations.
        print(f"codetenet: a file operation failed: {error}", file=sys.stderr)
        return EXIT_USAGE


def run() -> None:
    """Run the command line and exit with its exit code."""
    sys.exit(main())
