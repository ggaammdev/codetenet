"""Smoke test for scripts/eval_check.py --rules-from, without Claude.

--prepare-only builds the demo the check runs would use, and runs nothing.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "eval_check.py"
RULES = ROOT / "demo" / "base" / ".codetenet" / "rules"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        (sys.executable, str(SCRIPT), *args),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@needs_git
def test_rules_from_builds_the_demo_with_the_given_rules(tmp_path):
    rules_from = tmp_path / "rules"
    replaced = rules_from / "money" / "integer-cents.md"
    replaced.parent.mkdir(parents=True)
    original = (RULES / "money" / "integer-cents.md").read_text(encoding="utf-8")
    text = original.replace("integer number of cents", "whole number of cents")
    replaced.write_text(text, encoding="utf-8", newline="\n")
    out = tmp_path / "demo-repo"
    mode = ("--mode", "codetenet", "--prepare-only", "--repo", str(out))
    built = run(*mode, "--rules-from", str(rules_from))
    assert built.returncode == 0, built.stdout + built.stderr
    built_rule = out / ".codetenet" / "rules" / "money" / "integer-cents.md"
    assert built_rule.read_bytes() == replaced.read_bytes() != original.encode()
    other = out / ".codetenet" / "rules" / "python" / "no-print.md"
    assert other.read_bytes() == (RULES / "python" / "no-print.md").read_bytes()


def test_rules_from_needs_the_plain_check():
    for args in (("--mode", "baseline"), ("--mode", "codetenet", "--layered")):
        refused = run(*args, "--prepare-only", "--rules-from", "anywhere")
        assert refused.returncode == 2
        assert "--rules-from needs --mode codetenet, without --layered" in (
            refused.stderr
        )
