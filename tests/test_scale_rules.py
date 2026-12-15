"""Smoke test for scripts/make_scale_rules.py: 2,000 generated rules that pass lint."""

import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "make_scale_rules.py"


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_scale_rules_are_tagged_spread_evenly_and_pass_lint(tmp_path):
    out = tmp_path / "scale-rules"
    built = run(ROOT, sys.executable, str(SCRIPT), "--out", str(out))
    assert built.returncode == 0, built.stdout + built.stderr
    assert run(out, "git", "tag").stdout.split() == ["v1.0.0"]
    codetenet = (sys.executable, "-m", "codetenet", "rules")
    linted = run(ROOT, *codetenet, "lint", "--rule-set", str(out))
    assert linted.returncode == 0, linted.stdout + linted.stderr
    assert "2000 rules in 1 rule set(s), no problems." in linted.stdout
    listed = run(ROOT, *codetenet, "list", "--json", "--rules-dir", str(out / "rules"))
    rules = json.loads(listed.stdout)
    kinds = Counter((rule["kind"], rule["languages"][0]) for rule in rules)
    assert kinds == {
        ("regex", "python"): 534,
        ("regex", "typescript"): 533,
        ("regex", "java"): 533,
        ("ai", "python"): 134,
        ("ai", "typescript"): 133,
        ("ai", "java"): 133,
    }
    assert all(
        rule["paths"][0].startswith("legacy/") for rule in rules if rule["kind"] == "ai"
    )
