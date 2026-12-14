"""Smoke tests for the Claude Code plugin's manifests and the check skill."""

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
