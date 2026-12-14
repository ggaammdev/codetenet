"""Smoke tests for the Claude Code plugin's manifests and skills."""

import json
from pathlib import Path

import yaml

from codetenet import __version__

ROOT = Path(__file__).resolve().parent.parent


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_marketplace_lists_the_plugin_folder():
    marketplace = _json(ROOT / ".claude-plugin" / "marketplace.json")
    assert marketplace["name"] == "codetenet"
    assert [p["source"] for p in marketplace["plugins"]] == ["./plugin"]
    plugin = _json(ROOT / "plugin" / ".claude-plugin" / "plugin.json")
    assert plugin["name"] == "codetenet"
    assert plugin["version"] == __version__
    repo = "https://github.com/ggaammdev/codetenet"
    assert plugin["repository"] == marketplace["plugins"][0]["repository"] == repo


def test_check_skill_runs_only_codetenet_commands_and_edits_no_code():
    text = (ROOT / "plugin" / "skills" / "check" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    header = yaml.safe_load(text.split("---")[1])
    assert header["description"]
    assert header["argument-hint"] == "[--base REF]"
    assert "--no-fix" not in text
    assert "--fix-all" not in text
    bash_tools = [t for t in header["allowed-tools"] if t.startswith("Bash")]
    assert bash_tools == ["Bash(codetenet *)"]
    assert "Edit" not in header["allowed-tools"]
    assert "shell" not in header
    for command in ("codetenet --version", "codetenet prepare", "codetenet verify"):
        assert command in text
    assert "suggested_fix" in text


def test_propose_rules_skill_runs_only_codetenet_commands():
    text = (ROOT / "plugin" / "skills" / "propose-rules" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    header = yaml.safe_load(text.split("---")[1])
    assert header["description"]
    assert header["argument-hint"] == "[--draft-only]"
    assert header["allowed-tools"] == [
        "Bash(codetenet *)",
        "Read",
        "Write",
        "Edit",
        "Glob",
        "Grep",
        "Agent",
    ]
    assert "shell" not in header
    for command in (
        "codetenet survey",
        "sample-01.md",
        "codetenet rules lint --rules-dir",
        "codetenet check --paths",
        "codetenet rules accept",
        "codetenet rules reject",
        "## Evidence",
        "Switch on these linter rules",
    ):
        assert command in text
