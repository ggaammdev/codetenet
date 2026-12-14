"""Checks the demo's answer key, demo/expected.json, against the demo files."""

import difflib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pathspec
import pytest

from codetenet.model import LANGUAGE_EXTENSIONS, Rule
from codetenet.rules.loader import load_rules

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
BASE = DEMO / "base"
CHANGE = DEMO / "change"
KEY = json.loads((DEMO / "expected.json").read_text(encoding="utf-8"))
RULES = {rule.id: rule for rule in load_rules(BASE / ".codetenet" / "rules")}
SERVICES = ("orders-py", "web-ts", "billing-java")
MARKED = [
    (kind, entry, entry.get("rule_id") or entry["looks_like"])
    for kind in ("violations", "traps", "allowed", "hard_traps")
    for entry in KEY[kind]
]


def lines_of(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").split("\n")


def final_lines(file: str) -> list[str]:
    changed = CHANGE / file
    return lines_of(changed if changed.is_file() else BASE / file)


def changed_lines(file: str) -> set[int]:
    """The 1-based lines of the final file that the change adds or modifies."""
    if not (CHANGE / file).is_file():
        return set()
    new = lines_of(CHANGE / file)
    if not (BASE / file).is_file():
        return set(range(1, len(new) + 1))
    matcher = difflib.SequenceMatcher(a=lines_of(BASE / file), b=new, autojunk=False)
    return {
        number + 1
        for tag, _, _, start, end in matcher.get_opcodes()
        if tag != "equal"
        for number in range(start, end)
    }


def applies(rule: Rule, file: str) -> bool:
    languages = [
        language
        for language, extensions in LANGUAGE_EXTENSIONS.items()
        if file.endswith(extensions)
    ]
    if rule.languages and not set(languages) & set(rule.languages):
        return False
    if rule.paths and not pathspec.GitIgnoreSpec.from_lines(rule.paths).match_file(
        file
    ):
        return False
    excluded = pathspec.GitIgnoreSpec.from_lines(rule.exclude)
    return not (rule.exclude and excluded.match_file(file))


def service(entry: dict) -> str:
    return entry["file"].split("/")[1]


def test_counts_per_service():
    assert len(KEY["violations"]) == 42
    assert len(KEY["traps"]) == 18
    assert len(KEY["allowed"]) == 3
    assert len(KEY["old_violations"]) == 3
    assert len(KEY["hard_traps"]) == 6
    for kind, per_service in [
        ("violations", 14),
        ("traps", 6),
        ("allowed", 1),
        ("old_violations", 1),
        ("hard_traps", 2),
    ]:
        counts = Counter(service(entry) for entry in KEY[kind])
        assert counts == dict.fromkeys(SERVICES, per_service), kind


def test_every_rule_exists_and_is_violated_at_least_twice():
    assert len(RULES) == 12
    assert sum(rule.pattern is not None for rule in RULES.values()) == 4
    rule_ids = [rule_id for _, _, rule_id in MARKED]
    rule_ids += [entry["rule_id"] for entry in KEY["old_violations"]]
    assert set(rule_ids) <= set(RULES)
    counts = Counter(entry["rule_id"] for entry in KEY["violations"])
    assert all(counts[rule_id] >= 2 for rule_id in RULES), counts


@pytest.mark.parametrize(("kind", "entry", "rule_id"), MARKED)
def test_marked_line_is_a_changed_line_in_scope(kind, entry, rule_id):
    file, line = entry["file"], entry["line"]
    assert line in changed_lines(file), f"{kind}: {file}:{line} is not changed"
    assert final_lines(file)[line - 1].strip(), f"{kind}: {file}:{line} is blank"
    assert applies(RULES[rule_id], file), f"{rule_id} doesn't apply to {file}"


def test_entries_of_one_rule_are_more_than_two_lines_apart():
    entries = [(rule_id, entry["file"], entry["line"]) for _, entry, rule_id in MARKED]
    entries += [(e["rule_id"], e["file"], e["line"]) for e in KEY["old_violations"]]
    for index, (rule_id, file, line) in enumerate(entries):
        for other_id, other_file, other_line in entries[index + 1 :]:
            same = (rule_id, file) == (other_id, other_file)
            assert not (same and abs(line - other_line) <= 2), (rule_id, file, line)


def test_allowed_lines_carry_an_allow_comment():
    for entry in KEY["allowed"]:
        lines = final_lines(entry["file"])
        nearby = lines[entry["line"] - 2 : entry["line"]]
        marker = f"codetenet: allow {entry['rule_id']} "
        assert any(marker in line for line in nearby), entry


def test_old_violations_are_on_lines_the_change_does_not_touch():
    for entry in KEY["old_violations"]:
        file, line = entry["file"], entry["line"]
        base_line = lines_of(BASE / file)[line - 1]
        assert base_line.strip()
        assert final_lines(file)[line - 1] == base_line, entry
        assert line not in changed_lines(file), entry


def test_regex_violations_match_their_pattern():
    entries = KEY["violations"] + KEY["allowed"] + KEY["old_violations"]
    for entry in entries:
        pattern = RULES[entry["rule_id"]].pattern
        if pattern is not None:
            line = final_lines(entry["file"])[entry["line"] - 1]
            assert re.search(pattern, line), entry


def test_hard_traps_are_in_new_files():
    # New files only, so the lines of the rest of the key never move.
    for entry in KEY["hard_traps"]:
        assert (CHANGE / entry["file"]).is_file(), entry
        assert not (BASE / entry["file"]).exists(), entry


def test_traps_match_no_applicable_regex():
    for entry in KEY["traps"] + KEY["hard_traps"]:
        line = final_lines(entry["file"])[entry["line"] - 1]
        for rule in RULES.values():
            if rule.pattern is not None and applies(rule, entry["file"]):
                assert not re.search(rule.pattern, line), (rule.id, entry)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_make_demo_repo_builds_the_branch_with_open_changes(tmp_path):
    out = tmp_path / "demo-repo"
    script = ROOT / "scripts" / "make_demo_repo.py"
    subprocess.run(
        [sys.executable, str(script), "--out", str(out)],
        capture_output=True,
        check=True,
    )
    assert git(out, "branch", "--show-current").strip() == "feature/checkout"
    assert len(git(out, "rev-list", "main..HEAD").split()) == 1
    status = git(out, "status", "--porcelain").splitlines()
    assert any(line.startswith(" M ") for line in status)
    assert any(line.startswith("?? ") for line in status)
    for _, entry, _ in MARKED:
        assert (out / entry["file"]).read_bytes() == (
            CHANGE / entry["file"]
        ).read_bytes()
