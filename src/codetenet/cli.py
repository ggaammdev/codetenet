"""Command line: argument parsing, printing and exit codes."""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from codetenet import __version__
from codetenet.change.files import find_change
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
from codetenet.rules.lint import lint_rules
from codetenet.rules.loader import (
    find_rules_dir,
    load_rules,
    locate_rules_dir,
    rule_files,
)
from codetenet.rules.select import Selection, select_rules

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_USAGE = 2

NO_RULES_MESSAGE = """\
No .codetenet/rules/ folder found, so there is nothing to check yet.
To get started, run /codetenet:propose-rules in Claude Code to draft rules from
this repository, or write your own: see docs/rule-format.md."""


def _rules_dir(args: argparse.Namespace) -> Path:
    if args.rules_dir is not None:
        return Path(args.rules_dir)
    return find_rules_dir(Path.cwd())


def _rules_lint(args: argparse.Namespace) -> int:
    rules_dir = _rules_dir(args)
    problems = lint_rules(rules_dir)
    for problem in problems:
        print(f"{problem.file}: {problem.reason}")
    if problems:
        print(f"{len(problems)} problem(s) found.", file=sys.stderr)
        return EXIT_USAGE
    print(f"{len(rule_files(rules_dir))} rules, no problems.")
    return EXIT_OK


def _scope_text(rule: Rule) -> str:
    parts = [
        f"{name}: {', '.join(values)}"
        for name, values in (
            ("languages", rule.languages),
            ("paths", rule.paths),
            ("exclude", rule.exclude),
        )
        if values
    ]
    return "; ".join(parts) or "everywhere"


def _rule_summary(rule: Rule) -> dict[str, object]:
    return {
        "id": rule.id,
        "title": rule.title,
        "severity": rule.severity,
        "kind": rule.kind,
        "languages": list(rule.languages),
        "paths": list(rule.paths),
        "exclude": list(rule.exclude),
    }


def _rules_table(rules: list[Rule]) -> list[str]:
    rows = [("ID", "TITLE", "SEVERITY", "KIND", "SCOPE")]
    rows += [
        (rule.id, rule.title, rule.severity, rule.kind, _scope_text(rule))
        for rule in rules
    ]
    widths = [max(len(row[column]) for row in rows) for column in range(4)]
    return [
        "  ".join([*(cell.ljust(width) for cell, width in zip(row, widths)), row[4]])
        for row in rows
    ]


def _rules_list(args: argparse.Namespace) -> int:
    rules_dir = _rules_dir(args)
    rules = load_rules(rules_dir)
    if args.json:
        print(json.dumps([_rule_summary(rule) for rule in rules], indent=2))
    elif not rules:
        print(f"No rules in {rules_dir}.")
    else:
        print("\n".join(_rules_table(rules)))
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


def _print_handled(outcome: str, action: str, handled: list[HandledRule]) -> None:
    for rule in handled:
        print(f"{outcome} {rule.rule_id}: {action} {rule.file}")
    print(f"{outcome} {len(handled)} rule(s).")


def _load_check(
    args: argparse.Namespace,
) -> tuple[Change, list[Rule], Selection] | None:
    """Find the change and the rules, and select the rules for each file.

    Returns ``None`` when no rules folder is given or found.
    """
    paths = [Path(path) for path in args.paths] if args.paths else None
    change = find_change(Path.cwd(), base=args.base, paths=paths)
    if args.rules_dir is not None:
        rules_dir = Path(args.rules_dir)
    else:
        rules_dir = locate_rules_dir(Path.cwd())
        if rules_dir is None:
            return None
    rules = load_rules(rules_dir)
    return change, rules, select_rules(rules, change.files)


def _change_text(change: Change) -> str:
    if change.base is None:
        return "Checked in full: the files named with --paths."
    short = (change.merge_base or "")[:12]
    return f"Base: {change.base} (merge base {short})."


def _explain_lines(
    change: Change, rules: list[Rule], selection: Selection
) -> list[str]:
    lines = [
        _change_text(change),
        f"{len(change.files)} changed file(s), {len(rules)} rule(s).",
    ]
    for file_rules in selection.files:
        language = file_rules.file.language or "no language"
        lines += ["", f"{file_rules.file.path} ({language})"]
        lines += [
            f"  {rule.id}  [{rule.severity}, {rule.kind}]" for rule in file_rules.rules
        ] or ["  (no rules apply)"]
    lines.append("")
    if selection.unused:
        lines.append("Rules that apply to nothing in this change:")
        lines += [f"  {rule.id}" for rule in selection.unused]
    else:
        lines.append("Every rule applies to at least one changed file.")
    return lines


def _explain_json(change: Change, selection: Selection) -> dict[str, object]:
    return {
        "base": change.base,
        "merge_base": change.merge_base,
        "files": [
            {
                "path": file_rules.file.path,
                "language": file_rules.file.language,
                "rules": [rule.id for rule in file_rules.rules],
            }
            for file_rules in selection.files
        ],
        "unused_rules": [rule.id for rule in selection.unused],
    }


def _ai_rules_note(selection: Selection) -> str | None:
    ai_rules = {
        rule.id
        for file_rules in selection.files
        for rule in file_rules.rules
        if rule.kind == "ai"
    }
    if not ai_rules:
        return None
    return (
        f"{len(ai_rules)} AI rule(s) also apply to this change; "
        "run /codetenet:check in Claude Code to check them too."
    )


def _check(args: argparse.Namespace) -> int:
    loaded = _load_check(args)
    if loaded is None:
        print(NO_RULES_MESSAGE)
        return EXIT_OK
    change, rules, selection = loaded
    if args.explain:
        if args.json:
            print(json.dumps(_explain_json(change, selection), indent=2))
        else:
            print("\n".join(_explain_lines(change, rules, selection)))
        return EXIT_OK
    report = regex_report(change, selection)
    _print_report(report, args.json)
    if not args.json:
        note = _ai_rules_note(selection)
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
    change, _rules, selection = loaded
    run = prepare_run(change, selection)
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
    run = run_survey(Path.cwd())
    if args.json:
        print(json.dumps(survey_summary_json(run), indent=2))
    else:
        print("\n".join(survey_summary_text(run)))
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
    accept = _add_command(
        subparsers, "accept", "Move proposed rules to .codetenet/rules/.", _rules_accept
    )
    reject = _add_command(subparsers, "reject", "Delete proposed rules.", _rules_reject)
    for parser, nargs in ((accept, "*"), (reject, "+")):
        parser.add_argument(
            "rule_ids", metavar="RULE_ID", nargs=nargs, help="A rule's ID."
        )
    accept.add_argument("--all", action="store_true", help="Accept every one.")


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
    survey.add_argument("--json", action="store_true", help="Print JSON.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code."""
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
