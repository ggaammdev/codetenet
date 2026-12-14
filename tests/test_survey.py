"""Smoke tests for ``codetenet survey``: languages, folders, settings, sample."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from codetenet.cli import main
from codetenet.proposing.inventory import existing_rules
from codetenet.proposing.lint_settings import find_settings
from codetenet.proposing.sample import MAX_SAMPLE_FILES

ROOT = Path(__file__).resolve().parent.parent
DEMO_BASE = ROOT / "demo" / "base"
EXTENSIONS = {".py": "python", ".ts": "typescript", ".java": "java"}

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


@pytest.fixture
def demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repository holding a copy of demo/base/, nothing committed."""
    repo = tmp_path / "demo"
    shutil.copytree(DEMO_BASE, repo, ignore=shutil.ignore_patterns(".DS_Store"))
    subprocess.run(
        ["git", "init", "--quiet"], cwd=repo, capture_output=True, check=True
    )
    monkeypatch.chdir(repo)
    return repo


def survey(capsys: pytest.CaptureFixture[str]) -> tuple[dict, str]:
    assert main(["survey", "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    text = Path(summary["survey_file"]).read_text(encoding="utf-8")
    return summary, text


def sampled_paths(text: str) -> list[str]:
    sample = text.split("\n## Sample files\n", 1)[1]
    return re.findall(r"^### (\S+)$", sample, flags=re.MULTILINE)


def test_survey_counts_the_three_languages_and_lists_the_services(demo, capsys):
    expected: dict[str, dict[str, int]] = {}
    for path in DEMO_BASE.rglob("*"):
        language = EXTENSIONS.get(path.suffix)
        if language and ".codetenet" not in path.parts:
            entry = expected.setdefault(language, {"files": 0, "lines": 0})
            entry["files"] += 1
            entry["lines"] += len(path.read_text(encoding="utf-8").splitlines())
    summary, text = survey(capsys)
    assert summary["languages"] == expected
    assert summary["rules"] == 12
    run_dir = Path(summary["run_dir"])
    assert run_dir.parent.resolve() == (demo / ".codetenet" / ".runs").resolve()
    assert Path(summary["survey_file"]) == run_dir / "survey.md"
    for service in ("billing-java", "orders-py", "web-ts"):
        assert f"  - `{service}/`:" in text
    assert "- `money/integer-cents`: Money is an integer number of cents" in text


def test_sample_is_at_most_30_files_and_the_same_every_run(demo, capsys):
    _, first = survey(capsys)
    _, second = survey(capsys)
    paths = sampled_paths(first)
    assert 0 < len(paths) <= MAX_SAMPLE_FILES
    assert sampled_paths(second) == paths
    assert second == first
    assert {Path(path).suffix for path in paths} == set(EXTENSIONS)
    numbered = first.split("### services/orders-py/app/api/orders.py\n", 1)[1]
    assert re.search(r"^ 1 \| \S", numbered, flags=re.MULTILINE)


def test_settings_are_read_and_broken_files_are_listed(tmp_path):
    files = {
        "pyproject.toml": '[tool.ruff.lint]\nselect = ["E", "F"]\n[tool.mypy]\n',
        "web/.eslintrc.json": '{\n  // comment\n  "rules": {"eqeqeq": "error",'
        ' "no-console": ["off"],},\n}\n',
        "web/tsconfig.json": '{"compilerOptions": {"strict": true, /* x */},}\n',
        "web/eslint.config.js": "export default [];\n",
        "web/.prettierrc": "{ not json\n",
        "web/package.json": '{"name": "web"}\n',
    }
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    found = {item.path: item.details for item in find_settings(tmp_path, files)}
    assert found["pyproject.toml"] == (
        "tool sections: mypy, ruff",
        "ruff select: E, F",
    )
    assert found["web/.eslintrc.json"] == ("rules on: eqeqeq", "rules off: no-console")
    assert found["web/tsconfig.json"] == ("strict flags: strict=true",)
    assert found["web/eslint.config.js"][0].startswith("a JavaScript config")
    assert found["web/.prettierrc"][0].startswith("could not be read: ")
    assert "web/package.json" not in found

    rule = tmp_path / ".codetenet" / "rules" / "general" / "broken.md"
    rule.parent.mkdir(parents=True)
    rule.write_text("no header\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    rules = existing_rules(tmp_path)
    assert rules.rules == ()
    assert [problem.file for problem in rules.broken] == [
        ".codetenet/rules/general/broken.md"
    ]
