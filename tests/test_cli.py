"""Smoke tests for the command line."""

import ast
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent / "src" / "codetenet"


def claude_only(source: str) -> list[str]:
    """Return the strings in ``source`` that send the developer to Claude Code only.

    That is a string that names Claude Code without Codex, or a skill in
    Claude Code's form ``/codetenet:<skill>``. An f-string counts as one
    string, its placeholders as ``{}``; spaces and line breaks count as one.
    """
    tree = ast.parse(source)
    joined = [node for node in ast.walk(tree) if isinstance(node, ast.JoinedStr)]
    parts = {id(value) for node in joined for value in node.values}
    texts = [
        "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
        for node in joined
    ] + [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in parts
    ]
    texts = [" ".join(text.split()) for text in texts]
    return [
        text
        for text in texts
        if ("Claude Code" in text and "Codex" not in text) or "/codetenet:" in text
    ]


def test_engine_messages_name_both_tools():
    old = 'NOTE = f"{n} AI rule(s); run /codetenet:check " "in Claude\\nCode."\n'
    assert claude_only(old) == ["{} AI rule(s); run /codetenet:check in Claude Code."]
    for path in sorted(ENGINE.rglob("*.py")):
        assert claude_only(path.read_text(encoding="utf-8")) == [], path.name


def test_version_prints_0_4_0():
    result = subprocess.run(
        [sys.executable, "-m", "codetenet", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "0.4.0"
