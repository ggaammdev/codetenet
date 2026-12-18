"""Smoke tests for the team demo and its answer key, demo/team-expected.json.

Also covers scripts/make_demo_repo.py --rules-from, which builds the plain demo
with some of its rules replaced.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from codetenet.rules.loader import load_rules

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "make_demo_repo.py"
DEMO = ROOT / "demo"
BASE = DEMO / "base"
TEAM = DEMO / "team"
RULES = BASE / ".codetenet" / "rules"
KEY = json.loads((DEMO / "team-expected.json").read_text(encoding="utf-8"))
DEMO_KEY = json.loads((DEMO / "expected.json").read_text(encoding="utf-8"))
REPOSITORIES = ("orders-py", "billing-java", "web-ts")
GROUPS = ("shared", "single", "unseen")
# Where each planted request-ID middleware is registered: the file that builds
# the service's app, and the lines that demo/team/ adds to it.
REGISTRATIONS = {
    "orders-py": (
        "services/orders-py/app/main.py",
        "from app.middleware.request_id import RequestIdMiddleware",
        "app.add_middleware(RequestIdMiddleware)",
    ),
    "web-ts": (
        "services/web-ts/src/server.ts",
        'import { withCorrelationId } from "./middleware/correlationId";',
        "app.use(withCorrelationId);",
    ),
}

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False
    )


def git(repo: Path, *args: str) -> str:
    result = run(repo, "git", *args)
    assert result.returncode == 0, result.stderr
    return result.stdout


def files_of(folder: Path) -> list[str]:
    """The files under ``folder``, outside .git, as sorted relative POSIX paths."""
    return sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(folder).parts
    )


def service_files(name: str) -> dict[str, Path]:
    """Each file of a service repository, mapped to its source in demo/.

    A file of demo/team/ with the path of a base file replaces it.
    """
    base = {
        path: BASE / path
        for path in files_of(BASE)
        if path.startswith(f"services/{name}/")
    }
    team = {path: TEAM / name / path for path in files_of(TEAM / name)}
    assert team
    return base | team


@pytest.fixture(scope="module")
def team(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("team") / "demo-team"
    built = run(ROOT, sys.executable, str(SCRIPT), "--team", "--out", str(out))
    assert built.returncode == 0, built.stdout + built.stderr
    return out


@needs_git
def test_team_demo_has_three_service_repositories_and_an_empty_rules_one(team):
    assert sorted(path.name for path in team.iterdir()) == sorted(
        [*REPOSITORIES, "rules"]
    )
    for name in REPOSITORIES:
        repo = team / name
        assert git(repo, "branch", "--show-current").strip() == "main"
        assert git(repo, "rev-list", "--count", "HEAD").strip() == "2"
        assert git(repo, "status", "--porcelain") == ""
    rules = team / "rules"
    assert [path.name for path in rules.iterdir()] == [".git"]
    assert git(rules, "status", "--porcelain") == ""


@needs_git
def test_each_service_repository_holds_only_its_service_and_no_rule(team):
    for name in REPOSITORIES:
        repo = team / name
        expected = service_files(name)
        tracked = git(repo, "ls-files").splitlines()
        assert sorted(tracked) == sorted(expected) == files_of(repo)
        assert not any(".codetenet" in path for path in tracked)
        for path, source in expected.items():
            assert (repo / path).read_bytes() == source.read_bytes(), path


@needs_git
def test_the_planted_middlewares_are_registered_in_the_apps(team):
    for name, (path, *registration) in REGISTRATIONS.items():
        repo = team / name
        text = (repo / path).read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]
        assert all(line in lines for line in registration), path
        # demo/team/ only adds lines to the base file, in the second commit.
        rest = iter(lines)
        base = (BASE / path).read_text(encoding="utf-8").splitlines()
        assert all(line.strip() in rest for line in base), path
        changed = git(repo, "diff", "--name-only", "HEAD~1", "HEAD").splitlines()
        assert path in changed


@needs_git
def test_the_known_regex_rules_flag_only_the_old_violations(team):
    tried = run(
        team / "rules",
        *(sys.executable, "-m", "codetenet", "rules", "try", "--json"),
        *("--rules-dir", str(RULES)),
        *(arg for name in REPOSITORIES for arg in ("--repo", f"../{name}")),
    )
    assert tried.returncode == 0, tried.stderr
    flagged = {
        (rule["id"], place)
        for rule in json.loads(tried.stdout)["rules"]
        for repository in rule["repositories"]
        for place in repository["places"]
    }
    regex_rules = {rule.id for rule in load_rules(RULES) if rule.pattern}
    old = {
        (entry["rule_id"], f"{entry['file']}:{entry['line']}")
        for entry in DEMO_KEY["old_violations"]
        if entry["rule_id"] in regex_rules
    }
    assert flagged == old


def test_answer_key_names_each_rule_once_and_its_old_violations():
    named = [entry["rule_id"] for group in GROUPS for entry in KEY[group]]
    assert sorted(named) == sorted(rule.id for rule in load_rules(RULES))
    assert len(named) == len(set(named)) == 12
    for entry in KEY["shared"]:
        assert len(entry["repositories"]) >= 2
        assert set(entry["repositories"]) <= set(REPOSITORIES)
    assert {entry["repository"] for entry in KEY["single"]} <= set(REPOSITORIES)
    old_violations = [
        (entry["rule_id"], old["repository"], old["file"], old["line"])
        for group in GROUPS
        for entry in KEY[group]
        for old in entry.get("old_violations", [])
    ]
    assert sorted(old_violations) == sorted(
        (entry["rule_id"], entry["file"].split("/")[1], entry["file"], entry["line"])
        for entry in DEMO_KEY["old_violations"]
    )


def test_answer_key_names_both_conflicts_with_their_files():
    assert len(KEY["conflicts"]) == 2
    for conflict in KEY["conflicts"]:
        assert conflict["name"]
        sides = conflict["repositories"]
        assert len(sides) == 2 and set(sides) <= set(REPOSITORIES)
        for name, side in sides.items():
            assert side["does"] and side["markers"]
            assert len(side["files"]) >= 3
            for file in side["files"]:
                text = (TEAM / name / file).read_text(encoding="utf-8")
                assert all(marker in text for marker in side["markers"]), file
            # No other repository shows this side, so the two ways stay apart.
            for other in set(REPOSITORIES) - {name}:
                for path in service_files(other).values():
                    text = path.read_text(encoding="utf-8").lower()
                    for marker in side["markers"]:
                        assert marker.lower() not in text, (marker, path)


@needs_git
def test_rules_from_replaces_the_demo_rules_with_the_same_ids(tmp_path):
    rules_from = tmp_path / "rules"
    replaced = rules_from / "python" / "no-print.md"
    replaced.parent.mkdir(parents=True)
    original = (RULES / "python" / "no-print.md").read_text(encoding="utf-8")
    text = original.replace("never print", "not print()")
    replaced.write_text(text, encoding="utf-8", newline="\n")
    out = tmp_path / "demo-repo"
    args = (sys.executable, str(SCRIPT), "--rules-from", str(rules_from))
    built = run(ROOT, *args, "--out", str(out))
    assert built.returncode == 0, built.stdout + built.stderr
    committed = git(out, "show", "main:.codetenet/rules/python/no-print.md")
    assert committed == text != original
    for path in files_of(RULES):
        source = replaced if path == "python/no-print.md" else RULES / path
        built_rule = out / ".codetenet" / "rules" / path
        assert built_rule.read_bytes() == source.read_bytes(), path
    unknown = tmp_path / "unknown"
    (unknown / "python").mkdir(parents=True)
    (unknown / "python" / "no-prints.md").write_text(text, encoding="utf-8")
    refused = run(ROOT, *args[:2], "--rules-from", str(unknown), "--out", str(out))
    assert refused.returncode != 0
    assert "python/no-prints.md replace(s) no rule of the demo" in refused.stderr
