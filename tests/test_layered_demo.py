"""Smoke tests for the layered demo: scripts/make_demo_repo.py --layered."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "make_demo_repo.py"
LAYERS = {
    "company": {
        "api/validate-input-at-boundary",
        "arch/db-via-repository",
        "arch/no-business-logic-in-controllers",
        "config/no-hardcoded-urls",
        "errors/no-swallowed-errors",
        "general/no-todo-without-ticket",
        "logging/no-personal-data",
        "money/integer-cents",
    },
    "platform": {"java/no-system-out", "python/no-print"},
    "web-team": {"typescript/no-explicit-any"},
    "repository": {"naming/boolean-prefix"},
}
LOCKED = {"logging/no-personal-data", "money/integer-cents"}
LOCK = ".codetenet/rules.lock"
NO_PRINT_COPY = ".codetenet/shared/platform/rules/python/no-print.md"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="git is not installed"
)


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False
    )


def codetenet(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run(repo, sys.executable, "-m", "codetenet", *args)


def git(repo: Path, *args: str) -> str:
    result = run(repo, "git", *args)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture(scope="module")
def demos(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Build the plain demo and the layered demo once, side by side."""
    folder = tmp_path_factory.mktemp("demos")
    plain, layered = folder / "demo-repo", folder / "demo-repo-layered"
    for args in (["--out", str(plain)], ["--layered", "--out", str(layered)]):
        result = run(ROOT, sys.executable, str(SCRIPT), *args)
        assert result.returncode == 0, result.stdout + result.stderr
    return plain, layered


def throwaway_copy(layered: Path, name: str) -> Path:
    """Copy the layered demo next to it, so ../demo-rules still resolves."""
    copy = layered.parent / name
    shutil.copytree(layered, copy, symlinks=True)
    return copy


def test_layered_demo_has_twelve_rules_in_four_layers(demos):
    _, layered = demos
    listed = codetenet(layered, "rules", "list", "--json")
    assert listed.returncode == 0, listed.stderr
    rules = json.loads(listed.stdout)
    assert len(rules) == 12
    layers = {name: set() for name in LAYERS}
    for rule in rules:
        layers[rule["source"]].add(rule["id"])
    assert layers == LAYERS
    assert {rule["id"] for rule in rules if rule["locked"]} == LOCKED
    text = codetenet(layered, "rules", "list").stdout
    assert text.count("company (locked)") == 2
    # The base branch holds the config, the copies and the lock at v1.0.0.
    tracked = git(layered, "ls-tree", "-r", "--name-only", "main").splitlines()
    assert {".codetenet/config.toml", LOCK, NO_PRINT_COPY} <= set(tracked)
    lock = json.loads((layered / LOCK).read_text(encoding="utf-8"))
    assert [(s["name"], s["git"], s["tag"]) for s in lock["sources"]] == [
        ("company", "../demo-rules", "v1.0.0"),
        ("platform", "../demo-rules", "v1.0.0"),
        ("web-team", "../demo-rules", "v1.0.0"),
    ]
    assert git(layered, "branch", "--show-current").strip() == "feature/checkout"
    rules_repo = layered.parent / "demo-rules"
    assert git(rules_repo, "tag").split() == ["v1.0.0", "v1.1.0"]


def test_layered_demo_checks_the_change_as_the_plain_demo_does(demos):
    plain, layered = demos
    batches = []
    for repo in demos:
        prepared = codetenet(repo, "prepare", "--json")
        assert prepared.returncode in (0, 1), prepared.stderr
        run_dir = Path(json.loads(prepared.stdout)["run_dir"])
        batches.append({p.name: p.read_bytes() for p in run_dir.glob("batch-*.md")})
    assert batches[0]
    assert batches[0] == batches[1]
    reports = []
    for repo in demos:
        checked = codetenet(repo, "check", "--json")
        assert checked.returncode == 1, checked.stderr
        reports.append(json.loads(checked.stdout))
    plain_report, layered_report = reports
    sources = {rule: name for name, rules in LAYERS.items() for rule in rules}
    for finding in layered_report["findings"]:
        assert finding.pop("rule_source") == sources[finding["rule_id"]]
        finding["rule_source"] = "repository"
    assert layered_report["findings"] == plain_report["findings"]
    assert layered_report["allowed"] == plain_report["allowed"]


def test_sync_update_changes_only_the_lock_and_no_print(demos):
    _, layered = demos
    copy = throwaway_copy(layered, "update")
    before = set(git(copy, "status", "--porcelain").splitlines())
    synced = codetenet(copy, "rules", "sync", "--update")
    assert synced.returncode == 0, synced.stderr
    assert synced.stdout.count("v1.0.0 to v1.1.0") == 3
    after = set(git(copy, "status", "--porcelain").splitlines())
    assert before <= after
    assert after - before == {f" M {LOCK}", f" M {NO_PRINT_COPY}"}


def test_exceptions_in_the_layered_demo(demos):
    _, layered = demos
    copy = throwaway_copy(layered, "exceptions")
    config = copy / ".codetenet" / "config.toml"
    original = config.read_text(encoding="utf-8")
    todo = "general/no-todo-without-ticket"
    before = json.loads(codetenet(copy, "check", "--json").stdout)
    assert todo in {finding["rule_id"] for finding in before["findings"]}
    exception = '\n[[exceptions]]\nrule = "{}"\naction = "off"\nreason = "Demo."\n'
    config.write_text(original + exception.format(todo), encoding="utf-8")
    checked = codetenet(copy, "check", "--json")
    report = json.loads(checked.stdout)
    assert todo not in {finding["rule_id"] for finding in report["findings"]}
    assert [(e["rule_id"], e["action"]) for e in report["exceptions"]] == [
        (todo, "off")
    ]
    assert "Recorded exceptions (1):" in codetenet(copy, "check").stdout
    money = "money/integer-cents"
    config.write_text(original + exception.format(money), encoding="utf-8")
    refused = codetenet(copy, "check")
    assert refused.returncode == 2
    assert f'rule "{money}" is locked by the source "company"' in refused.stderr


def test_layered_demo_with_the_extra_rules_as_a_fourth_source(tmp_path):
    out = tmp_path / "demo-repo-layered"
    args = ["--layered", "--extra-rules", "--out", str(out)]
    built = run(ROOT, sys.executable, str(SCRIPT), *args)
    assert built.returncode == 0, built.stdout + built.stderr
    listed = codetenet(out, "rules", "list", "--json")
    assert listed.returncode == 0, listed.stderr
    rules = json.loads(listed.stdout)
    extra = [rule for rule in rules if rule["source"] == "extra"]
    assert (len(rules), len(extra)) == (36, 24)
    assert all(rule["kind"] == "ai" and len(rule["languages"]) == 1 for rule in extra)
    linted = codetenet(out, "rules", "lint")
    assert linted.returncode == 0, linted.stdout + linted.stderr
    assert "36 rules in 5 layer(s), no problems." in linted.stdout
    lock = json.loads((out / LOCK).read_text(encoding="utf-8"))
    assert [s["name"] for s in lock["sources"]][-1] == "extra"
