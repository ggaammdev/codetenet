"""Command line: argument parsing, printing and exit codes."""

import argparse
import sys
from collections.abc import Sequence

from codetenet import __version__

EXIT_USAGE = 2


def _not_implemented(args: argparse.Namespace) -> int:
    print(f"codetenet {args.command_name}: not implemented yet", file=sys.stderr)
    return EXIT_USAGE


def _add_command(
    subparsers: "argparse._SubParsersAction[argparse.ArgumentParser]",
    name: str,
    help_text: str,
    command_name: str | None = None,
) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(name, help=help_text)
    parser.set_defaults(func=_not_implemented, command_name=command_name or name)
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with every sub-command registered."""
    parser = argparse.ArgumentParser(
        prog="codetenet",
        description="Check a change against your company's coding rules.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(title="commands", metavar="COMMAND")

    rules = commands.add_parser("rules", help="Work with rule files.")
    rules_commands = rules.add_subparsers(title="rules commands", metavar="COMMAND")
    _add_command(rules_commands, "lint", "Validate rule files.", "rules lint")
    _add_command(rules_commands, "list", "List the rules.", "rules list")
    _add_command(rules_commands, "accept", "Accept proposed rules.", "rules accept")

    _add_command(commands, "check", "Check the change with regex rules only.")
    _add_command(commands, "prepare", "Run regex rules and write AI batches.")
    _add_command(commands, "verify", "Verify AI findings and print the report.")
    _add_command(commands, "survey", "Summarise the repository for rule proposals.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code."""
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    return func(args)


def run() -> None:
    """Run the command line and exit with its exit code."""
    sys.exit(main())
