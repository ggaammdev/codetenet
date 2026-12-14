"""Smoke tests for `codetenet rules lint` and `codetenet rules list`."""

import json

from test_loader import AI_RULE, REGEX_RULE, write_rule

from codetenet.cli import main
from codetenet.rules.lint import Problem, lint_rules

NO_MATCH = REGEX_RULE.replace("pattern: '^\\s*print\\('", "pattern: 'console\\.log'")


def test_pattern_not_matching_dont_example_is_reported(tmp_path):
    write_rule(tmp_path, "python/no-print", NO_MATCH)
    assert lint_rules(tmp_path) == [
        Problem(
            "python/no-print.md",
            "the pattern 'console\\.log' matches no line of Don't example 1. "
            "Fix the pattern or the example.",
        )
    ]


def test_all_problems_are_collected(tmp_path):
    write_rule(tmp_path, "python/no-print", NO_MATCH)
    write_rule(
        tmp_path,
        "python/bad-regex",
        REGEX_RULE.replace("python/no-print", "python/bad-regex")
        .replace("pattern: '^\\s*print\\('", "pattern: '('")
        .replace("[python]", "[python, cobol]"),
    )
    write_rule(
        tmp_path,
        "python/matches-do",
        REGEX_RULE.replace("python/no-print", "python/matches-do").replace(
            "pattern: '^\\s*print\\('", "pattern: 'order_id'"
        ),
    )
    write_rule(tmp_path, "python/broken", REGEX_RULE.split("## Do\n")[0])
    problems = lint_rules(tmp_path)
    assert [problem.file for problem in problems] == [
        "python/bad-regex.md",
        "python/bad-regex.md",
        "python/broken.md",
        "python/matches-do.md",
        "python/no-print.md",
    ]
    reasons = [problem.reason for problem in problems]
    assert reasons[0].startswith("unknown language 'cobol'")
    assert reasons[1].startswith("the pattern '(' is not a valid regex")
    assert reasons[2].startswith("the id 'python/no-print' does not match")
    assert reasons[3].startswith("the pattern 'order_id' matches Do example 1")
    assert reasons[4].startswith("the pattern 'console\\.log' matches no line")


def test_clean_folder_exits_0(tmp_path, capsys):
    write_rule(tmp_path, "python/no-print", REGEX_RULE)
    write_rule(tmp_path, "arch/db-via-repository", AI_RULE)
    assert main(["rules", "lint", "--rules-dir", str(tmp_path)]) == 0
    assert "2 rules, no problems" in capsys.readouterr().out


def test_lint_command_names_broken_file_and_reason(tmp_path, capsys):
    write_rule(tmp_path, "arch/db-via-repository", AI_RULE)
    write_rule(tmp_path, "python/no-print", NO_MATCH)
    assert main(["rules", "lint", "--rules-dir", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "python/no-print.md: the pattern 'console\\.log' matches no line" in out
    assert "arch/" not in out


def test_list_command_text_and_json(tmp_path, capsys):
    write_rule(tmp_path, "python/no-print", REGEX_RULE)
    write_rule(tmp_path, "arch/db-via-repository", AI_RULE)
    assert main(["rules", "list", "--rules-dir", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["ID", "TITLE", "SEVERITY", "KIND", "SCOPE"]
    assert lines[2].startswith("python/no-print ")
    assert "must      regex  languages: python; paths: src/**" in lines[2]

    assert main(["rules", "list", "--json", "--rules-dir", str(tmp_path)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [(r["id"], r["kind"]) for r in data] == [
        ("arch/db-via-repository", "ai"),
        ("python/no-print", "regex"),
    ]


def test_missing_rules_dir_exits_2(tmp_path, capsys):
    assert main(["rules", "list", "--rules-dir", str(tmp_path / "missing")]) == 2
    assert "does not exist" in capsys.readouterr().err


def test_invalid_utf8_file_is_reported_by_name(tmp_path, capsys):
    write_rule(tmp_path, "python/no-print", REGEX_RULE)
    (tmp_path / "python" / "latin1.md").write_bytes(b"---\ntitle: caf\xe9\n---\n")
    assert main(["rules", "lint", "--rules-dir", str(tmp_path)]) == 2
    assert "python/latin1.md: the file is not valid UTF-8" in capsys.readouterr().out


def test_paths_are_relative_to_the_git_root(tmp_path):
    (tmp_path / ".git").mkdir()
    rules_dir = tmp_path / ".codetenet" / "rules"
    write_rule(rules_dir, "python/no-print", NO_MATCH)
    problems = lint_rules(rules_dir)
    assert [problem.file for problem in problems] == [
        ".codetenet/rules/python/no-print.md"
    ]
