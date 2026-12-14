"""Smoke tests for the command line."""

import subprocess
import sys

from codetenet.cli import main


def test_version_prints_0_1_0():
    result = subprocess.run(
        [sys.executable, "-m", "codetenet", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "0.1.0"


def test_unimplemented_command_exits_2(capsys):
    assert main(["rules", "accept"]) == 2
    assert "not implemented yet" in capsys.readouterr().err
