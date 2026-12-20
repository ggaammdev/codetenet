# Security

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.5.x   | Yes       |
| 0.4.x   | No        |
| 0.3.x   | No        |
| 0.2.x   | No        |
| 0.1.x   | No        |

Security fixes go into the newest 0.5.x release.

## Reporting a vulnerability

Report a vulnerability privately through GitHub's private vulnerability reporting: [open a private report](https://github.com/ggaammdev/codetenet/security/advisories/new). Never report it in a public issue, pull request or discussion.

Please include:

- What the problem is and what an attacker could do with it.
- The steps, files or commands that show it, as small as you can make them.
- The CodeTenet version (`codetenet --version`), the Claude Code version (`claude --version`) or the Codex version (`codex --version`), and your operating system.
- Whether the problem is in the `codetenet` engine, the plugin's skills in Claude Code or Codex, or a rule file.

Leave out private code and secrets; a made-up example that shows the same problem is enough. The report stays private while the problem is looked into and fixed.

## What CodeTenet does and does not do

These facts set the limits of what CodeTenet can expose. [How it works](docs/how-it-works.md#privacy) has the details.

- **The engine makes no AI calls, and only `codetenet rules sync` uses the network.** That command runs git, with your machine's own git credentials, to fetch the shared rule sets your `.codetenet/config.toml` names; it copies only their manifests and Markdown rule files and runs nothing from them. Every other command reads your repository through git and local files only, and writes run folders under `.codetenet/.runs/`. There is no server, no account and no telemetry.
- **The checked code is read as text.** The engine never runs, compiles or installs the code it checks.
- **The skills run only `codetenet` commands.** They change none of your code: the check skill only shows a report, and the rule proposal skill writes only rule drafts into `.codetenet/proposed/`, which move to `.codetenet/rules/` only when you accept them. Any fix is ordinary Claude Code or Codex work that you ask for and review.
- **Your code is only seen by the Claude Code or Codex you already use**, under the account you signed in with and its settings. CodeTenet sends it nowhere else.
- **A shared rule set is instructions for the checker.** Claude or Codex reads its rules when it judges a change, so add only rule sets from sources you trust. The engine refuses a copy that doesn't match the lock file that pins it, so a copy edited by hand never reaches a check.

A problem that breaks one of these is a vulnerability: please report it as above.
