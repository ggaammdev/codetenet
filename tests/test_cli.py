"""Smoke tests for the command line."""

import subprocess
import sys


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
