# CodeTenet

CodeTenet checks your change against your company's coding rules before you open a pull request, and lists what breaks them with a suggested fix for each finding. It never changes your code.

- **Rules live in your repository** under `.codetenet/rules/`, one Markdown file per rule, each with a "Do" and a "Don't" example.
- **Two kinds of rules.** A rule with a regex pattern is checked by regex: fast, free and repeatable. A rule without one is judged by AI in Claude Code.
- **Only your change is checked:** everything on your branch that differs from the base branch, including uncommitted and new files.
- **The engine makes no AI or network calls.** It prepares batches for Claude Code to judge, then verifies every AI finding against your code.
- **Languages:** Python, TypeScript and JavaScript, and Java. The checked code is read as text, never compiled or run.

## Requirements

- Python 3.12 or later
- git
- Claude Code, for AI-judged rules

## Development

See [docs/dev.md](docs/dev.md).

## License

Apache License 2.0. See [LICENSE](LICENSE).
