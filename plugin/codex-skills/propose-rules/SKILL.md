---
name: propose-rules
description: Propose coding rules from code that already follows them, in one of two modes. In a code repository, it drafts rules for that repository from its own code into .codetenet/proposed/. With --rule-set DIR and 2 to 5 --repo PATH, in a rules repository, it drafts a shared rule set into DIR/proposed/ from what local clones of one team's repositories agree on, and puts each conflict between them to the developer. Read-only agents read a sample of the code; the skill drafts up to 10 rules (regex or AI) with Do and Don't examples and evidence, has the engine lint them and count where they would flag code, lists the conventions a standard linter rule can check instead, and lets the developer accept, change or reject each draft. It changes no code and runs no git. Use when the developer wants to start or extend a repository's CodeTenet rules or a team's rule set, or asks which conventions their code follows.
---

# CodeTenet propose-rules

Propose coding rules from the conventions that code already follows, for the developer to approve one by one. This skill has two modes, and the arguments alone choose one:

- **Repository mode:** `$codetenet:propose-rules [--draft-only]`, run in a code repository. It drafts rules for that repository from its own code, into `.codetenet/proposed/`.
- **Rule-set mode:** `$codetenet:propose-rules --rule-set DIR --repo PATH --repo PATH [--repo PATH]... [--draft-only]`, run in a rules repository. It drafts a shared rule set from what 2 to 5 local clones of one team's repositories agree on, into `DIR/proposed/`, and puts each conflict between them to the developer.

This skill writes rule drafts and nothing else. In either mode, it never changes the developer's code, runs no git command, never commits, tags or pushes, never runs `codetenet rules sync`, fetches and clones nothing, and runs no command in the shell but `codetenet` and commands that only list, show and search files. Each mode's file names the only files that mode creates and changes.

Run every `codetenet` command on its own: no `cd`, no `&&`, no pipes. The shell runs `codetenet` commands and commands that only list, show and search files; never a command that creates, changes or deletes a file, never git, and never the network.

Arguments: the words the developer wrote after the skill's name in their message.

## 1. Check the engine and choose the mode

Run `codetenet --version`. If the command is not found, tell the developer to install it with `uv tool install codetenet` (or `pipx install codetenet`), and stop.

This skill needs CodeTenet 0.3.0 or later. If the version is lower, tell the developer to upgrade with `uv tool upgrade codetenet` (or `pipx upgrade codetenet`), and stop.

Then choose the mode from the arguments alone, not from the folder you are in. The options are `--rule-set DIR`, `--repo PATH` (repeated) and `--draft-only`:

- neither `--rule-set` nor `--repo`: the repository mode;
- `--rule-set DIR` and 2 to 5 `--repo PATH`: the rule-set mode;
- anything else, such as `--repo` without `--rule-set`, `--rule-set` without `--repo`, or fewer than 2 or more than 5 `--repo`: no mode. Write nothing, run no other command, and read no other file. Say what is wrong, show the two forms above with where each one runs, and stop. The rule-set mode reads 2 to 5 repositories of one team, never more: don't survey part of them, and don't look for other repositories yourself.

**Read the chosen mode's file** whole with the shell, from its first line to its last, before any of the mode's steps, and follow it. It is in the folder of this `SKILL.md`:

- repository mode: `repository.md`
- rule-set mode: `rule-set.md`

The shell cuts a long output in the middle, so print the file in parts of at most 100 lines, one after another, until you have printed its last line. Read only the chosen mode's file: don't read the other mode's file, and don't list, search or print either one in any other way. The file holds the mode's own instructions and its steps 2 to 9, which go on from this step. If the shell can't read it, show its message as it is, and stop.
