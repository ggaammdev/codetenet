"""Smoke tests for rule selection and ``codetenet check --explain``."""

import json
import subprocess
from pathlib import Path

from codetenet.cli import main
from codetenet.model import ChangedFile, CodeExample, Rule
from codetenet.rules.select import select_rules


def rule(
    rule_id: str,
    languages: tuple[str, ...] = (),
    paths: tuple[str, ...] = (),
    exclude: tuple[str, ...] = (),
) -> Rule:
    return Rule(
        id=rule_id,
        title=rule_id,
        severity="must",
        languages=languages,
        paths=paths,
        exclude=exclude,
        pattern=None,
        statement="Statement.",
        why="Reason.",
        dont_examples=(CodeExample("", "bad"),),
        do_examples=(CodeExample("", "good"),),
        source_path=Path(f"{rule_id}.md"),
    )


def changed(path: str, language: str | None) -> ChangedFile:
    return ChangedFile(path=path, language=language, changed_lines=((1, 1),))


FILES = (
    changed("src/app/api/orders.py", "python"),
    changed("src/app/tests/test_orders.py", "python"),
    changed("web/src/routes/cart.ts", "typescript"),
    changed("README.md", None),
)


def selected_ids(rules: list[Rule]) -> dict[str, list[str]]:
    selection = select_rules(rules, FILES)
    return {
        item.file.path: [rule.id for rule in item.rules] for item in selection.files
    }


def test_language_match():
    result = selected_ids([rule("python/no-print", languages=("python",))])
    assert result == {
        "src/app/api/orders.py": ["python/no-print"],
        "src/app/tests/test_orders.py": ["python/no-print"],
        "web/src/routes/cart.ts": [],
        "README.md": [],
    }


def test_path_glob():
    result = selected_ids([rule("arch/api", paths=("**/api/**", "**/routes/**"))])
    assert [path for path, ids in result.items() if ids] == [
        "src/app/api/orders.py",
        "web/src/routes/cart.ts",
    ]


def test_exclude():
    result = selected_ids(
        [rule("python/no-print", languages=("python",), exclude=("**/tests/**",))]
    )
    assert [path for path, ids in result.items() if ids] == ["src/app/api/orders.py"]


def test_rule_without_languages_applies_to_every_text_file():
    result = selected_ids([rule("general/no-todo"), rule("docs/x", paths=("*.md",))])
    assert all("general/no-todo" in ids for ids in result.values())
    assert result["README.md"] == ["general/no-todo", "docs/x"]


def test_rules_that_apply_to_nothing_are_listed():
    rules = [rule("java/no-system-out", languages=("java",)), rule("general/x")]
    selection = select_rules(rules, FILES)
    assert [item.id for item in selection.unused] == ["java/no-system-out"]


def test_check_explain_in_a_repository(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)
    rules_dir = tmp_path / ".codetenet" / "rules" / "python"
    rules_dir.mkdir(parents=True)
    rules_dir.joinpath("no-print.md").write_text(
        "---\nid: python/no-print\ntitle: No print\nseverity: must\n"
        "languages: [python]\npattern: 'print\\('\n---\n\nUse the logger.\n\n"
        "## Why\n\nLogs.\n\n## Don't\n\n```python\nprint(1)\n```\n\n"
        "## Do\n\n```python\nlog(1)\n```\n",
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "ui.ts").write_text("let x = 1;\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert main(["check", "--explain", "--json", "--paths", "app.py", "ui.ts"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["files"] == [
        {"path": "app.py", "language": "python", "rules": ["python/no-print"]},
        {"path": "ui.ts", "language": "typescript", "rules": []},
    ]
    assert output["unused_rules"] == []

    assert main(["check", "--explain", "--paths", "ui.ts"]) == 0
    text = capsys.readouterr().out
    assert "ui.ts (typescript)\n  (no rules apply)" in text
    assert "Rules that apply to nothing in this change:\n  python/no-print" in text
