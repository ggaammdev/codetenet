"""Explain a check: which rules apply to each changed file (``check --explain``).

Also the note ``codetenet check`` adds when AI rules apply, which only the
skill in Claude Code or Codex can check.
"""

from codetenet.model import Change, Rule
from codetenet.rules.select import Selection


def change_text(change: Change) -> str:
    """Return one line that says what the change was compared with."""
    if change.base is None:
        return "Checked in full: the files named with --paths."
    short = (change.merge_base or "")[:12]
    return f"Base: {change.base} (merge base {short})."


def explain_lines(change: Change, rules: list[Rule], selection: Selection) -> list[str]:
    """Return, as lines of text, the rules that apply to each changed file."""
    lines = [
        change_text(change),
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


def explain_json(change: Change, selection: Selection) -> dict[str, object]:
    """Return the rules that apply to each changed file, ready for JSON."""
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


def ai_rules_note(selection: Selection) -> str | None:
    """Return a note that AI rules apply too and need the skill, or ``None``."""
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
        "run codetenet:check in Claude Code or Codex to check them too."
    )
