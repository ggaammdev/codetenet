"""Build the demo git repository from demo/base/ and demo/change/.

Usage: uv run python scripts/make_demo_repo.py [--layered [--extra-rules]]
           [--out FOLDER]

The repository gets demo/base/ committed on `main`, then the branch
`feature/checkout` with demo/change/ laid over it. Half of the changed files
are committed on the branch and the other half are left uncommitted, so a
check sees committed changes, unstaged edits of tracked files and untracked
new files at the same time. The split is the same on every run.

Without --layered the folder is build/demo-repo/, with the demo's 12 rules in
.codetenet/rules/.

With --layered the folder is build/demo-repo-layered/, and the rules come from
shared rule sets. The script first builds the rules repository demo-rules/ next
to it, from the same 12 rule files: the rule sets company/, platform/ and
teams/web/, tagged v1.0.0. The demo repository names them as the sources
company, platform and web-team in .codetenet/config.toml, keeps
naming/boolean-prefix as its own rule, and runs `codetenet rules sync`; the
config, the copies and the lock are committed on `main` with the project.
Then the change is laid over it as in the plain demo. Last, the rules
repository gets one more sentence in the `## Why` of python/no-print, tagged
v1.1.0, so `codetenet rules sync --update` has an update to take.

With --extra-rules the rules repository also holds demo/extra-rules/, the scale
test's 24 extra AI rules, as the rule set extra/, and the demo repository names
it as a fourth source, extra. The demo change follows those rules, so any
finding on them is a false finding.
"""

import argparse
import json
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
BUILD = ROOT / "build"
DEFAULT_OUT = BUILD / "demo-repo"
LAYERED_OUT = BUILD / "demo-repo-layered"
BRANCH = "feature/checkout"
BASE_MESSAGE = "Shop back end: orders, web API, billing"
CHANGE_MESSAGE = "Add discount codes, checkout and refunds"
SKIPPED_NAMES = {".DS_Store"}
GIT_SETTINGS = [
    "-c",
    "user.name=CodeTenet Demo",
    "-c",
    "user.email=demo@example.invalid",
    "-c",
    "core.autocrlf=false",
    "-c",
    "commit.gpgsign=false",
]

RULES_DIR = ".codetenet/rules"
RULES_REPO = "demo-rules"
"""The rules repository's folder name, next to the layered demo repository."""
RULES_GIT = f"../{RULES_REPO}"
"""The sources' ``git`` value: relative to the demo repository's root, so the
config holds no path of this machine."""
FIRST_TAG, UPDATE_TAG = "v1.0.0", "v1.1.0"
RULES_MESSAGE = "Company, platform and web team rule sets"
UPDATE_MESSAGE = "python/no-print: say what the logger adds"
UPDATED_RULE = "platform/rules/python/no-print.md"
UPDATE_ANCHOR = "and can't be searched."
UPDATE_SENTENCE = (
    " With the logger, operations can also turn a module's output up or down in "
    "the settings, without a change to the code."
)


@dataclass(frozen=True)
class Layer:
    """A shared rule set of the layered demo, and the source that names it."""

    name: str
    folder: str
    rules: tuple[str, ...]
    manifest: str
    paths: tuple[str, ...] = ()


LAYERS = (
    Layer(
        "company",
        "company",
        (
            "api/validate-input-at-boundary",
            "arch/db-via-repository",
            "arch/no-business-logic-in-controllers",
            "config/no-hardcoded-urls",
            "errors/no-swallowed-errors",
            "general/no-todo-without-ticket",
            "logging/no-personal-data",
            "money/integer-cents",
        ),
        "# The company's rules. No exception can switch off the locked ones.\n"
        'locked = ["logging/no-personal-data", "money/*"]\n',
    ),
    Layer(
        "platform",
        "platform",
        ("java/no-system-out", "python/no-print"),
        "# The platform team's rules. None is locked.\n",
    ),
    Layer(
        "web-team",
        "teams/web",
        ("typescript/no-explicit-any",),
        "# The web team's rules. None is locked.\n",
        ("services/web-ts/**",),
    ),
)
OWN_RULES = ("naming/boolean-prefix",)
"""The layered demo repository's own rules, in .codetenet/rules/."""
EXTRA_RULES = DEMO / "extra-rules"
EXTRA_SOURCE = "extra"
"""The scale test's fourth source: demo/extra-rules/ as the rule set extra/."""


def git(repo: Path, *args: str) -> None:
    """Run one git command in ``repo`` and fail with its output if it fails."""
    result = subprocess.run(
        ["git", *GIT_SETTINGS, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{result.stderr}")


def files_under(root: Path) -> list[str]:
    """Return the files under ``root`` as sorted relative POSIX paths."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name not in SKIPPED_NAMES
    )


def copy_files(source: Path, target: Path, relative_paths: list[str]) -> None:
    """Copy files byte for byte, creating folders as needed."""
    for relative in relative_paths:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / relative, destination)


def split_change(base: Path, change: Path) -> tuple[list[str], list[str]]:
    """Split the change into files to commit and files to leave uncommitted.

    New and modified files are split separately, alternating in path order,
    so both halves contain new files and modified files.
    """
    changed = files_under(change)
    new = [path for path in changed if not (base / path).is_file()]
    modified = [path for path in changed if (base / path).is_file()]
    for path in modified:
        if (base / path).read_bytes() == (change / path).read_bytes():
            raise SystemExit(f"demo/change/{path} is identical to demo/base/{path}")
    committed = new[0::2] + modified[0::2]
    uncommitted = new[1::2] + modified[1::2]
    return sorted(committed), sorted(uncommitted)


def _make_writable_and_retry(
    function: Callable[[str], object], path: str, _error: BaseException
) -> None:
    # git marks its object files read-only, which stops rmtree on Windows.
    Path(path).chmod(stat.S_IWRITE)
    function(path)


def prepare_out(out: Path) -> None:
    """Make ``out`` an empty folder. Only folders strictly inside build/ are deleted."""
    if out.exists():
        resolved, build_dir = out.resolve(), BUILD.resolve()
        if resolved == build_dir or not resolved.is_relative_to(build_dir):
            raise SystemExit(
                f"{out} already exists and is not a folder inside {BUILD}. "
                "Remove it yourself or choose another --out, such as build/demo-repo."
            )
        shutil.rmtree(out, onexc=_make_writable_and_retry)
    out.mkdir(parents=True)


def init_repo(out: Path) -> None:
    """Make ``out`` an empty git repository on the branch ``main``."""
    git(out, "init", "--quiet", "--initial-branch=main")
    git(out, "config", "core.autocrlf", "false")


def commit_all(out: Path, message: str) -> None:
    """Commit every file in ``out``, ignored ones too."""
    git(out, "add", "--all", "--force", ".")
    git(out, "commit", "--quiet", "--no-verify", "-m", message)


def apply_change(out: Path, committed: list[str], uncommitted: list[str]) -> None:
    """Start the feature branch: commit one half of the change, leave the other."""
    change = DEMO / "change"
    git(out, "checkout", "--quiet", "-b", BRANCH)
    copy_files(change, out, committed)
    git(out, "add", "--force", "--", *committed)
    git(out, "commit", "--quiet", "--no-verify", "-m", CHANGE_MESSAGE)
    copy_files(change, out, uncommitted)


def build(out: Path) -> tuple[list[str], list[str]]:
    """Build the demo repository in ``out``; return the committed and open files."""
    base, change = DEMO / "base", DEMO / "change"
    committed, uncommitted = split_change(base, change)
    prepare_out(out)
    init_repo(out)
    copy_files(base, out, files_under(base))
    commit_all(out, BASE_MESSAGE)
    apply_change(out, committed, uncommitted)
    return committed, uncommitted


def rule_files(rule_ids: Iterable[str]) -> list[str]:
    """Return the files of the given rules, relative to a rules folder."""
    return [f"{rule_id}.md" for rule_id in rule_ids]


def check_layers(demo_rules: Path) -> None:
    """Fail unless the layers hold each of the demo's rules exactly once."""
    assigned = [rule for layer in LAYERS for rule in layer.rules] + list(OWN_RULES)
    if sorted(rule_files(assigned)) != files_under(demo_rules):
        raise SystemExit(
            f"The layers in {Path(__file__).name} don't hold each rule of "
            f"{demo_rules.relative_to(ROOT).as_posix()} exactly once. "
            "Update LAYERS and OWN_RULES to match the rule files."
        )


def build_rules_repo(out: Path, demo_rules: Path, extra_rules: bool = False) -> None:
    """Build the rules repository in ``out``, with its rule sets tagged v1.0.0.

    With ``extra_rules``, demo/extra-rules/ is copied in as the rule set extra/.
    """
    prepare_out(out)
    init_repo(out)
    for layer in LAYERS:
        rule_set = out / layer.folder
        copy_files(demo_rules, rule_set / "rules", rule_files(layer.rules))
        manifest = rule_set / "codetenet-ruleset.toml"
        manifest.write_text(layer.manifest, encoding="utf-8", newline="\n")
    if extra_rules:
        copy_files(EXTRA_RULES, out / EXTRA_SOURCE, files_under(EXTRA_RULES))
    commit_all(out, RULES_MESSAGE)
    git(out, "tag", FIRST_TAG)


def tag_update(rules_repo: Path) -> None:
    """Add one sentence to the ``## Why`` of python/no-print and tag v1.1.0."""
    path = rules_repo / UPDATED_RULE
    text = path.read_text(encoding="utf-8")
    if text.count(UPDATE_ANCHOR) != 1:
        raise SystemExit(
            f"{UPDATE_ANCHOR!r} is not once in {UPDATED_RULE}. Update UPDATE_ANCHOR "
            f"in {Path(__file__).name} to a phrase of its ## Why."
        )
    text = text.replace(UPDATE_ANCHOR, UPDATE_ANCHOR + UPDATE_SENTENCE)
    path.write_text(text, encoding="utf-8", newline="\n")
    git(rules_repo, "commit", "--quiet", "--no-verify", "-am", UPDATE_MESSAGE)
    git(rules_repo, "tag", UPDATE_TAG)


def config_text(extra_rules: bool = False) -> str:
    """Return the layered demo's .codetenet/config.toml; ``extra`` last if asked."""
    blocks = [
        "# Shared rule sets: codetenet rules sync copies them to .codetenet/shared/."
    ]
    sources = [(layer.name, layer.folder, layer.paths) for layer in LAYERS]
    if extra_rules:
        sources.append((EXTRA_SOURCE, EXTRA_SOURCE, ()))
    for name, folder, paths in sources:
        lines = [
            "[[sources]]",
            f"name = {json.dumps(name)}",
            f"git = {json.dumps(RULES_GIT)}",
            f"folder = {json.dumps(folder)}",
        ]
        if paths:
            lines.append(f"paths = {json.dumps(list(paths))}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def sync_rules(repo: Path) -> None:
    """Run this project's ``codetenet rules sync`` in ``repo``."""
    result = subprocess.run(
        [sys.executable, "-m", "codetenet", "rules", "sync"],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"codetenet rules sync failed in {repo}:\n{result.stdout}{result.stderr}"
            "Run this script with uv run, so that Python finds codetenet."
        )


def build_layered(out: Path, extra_rules: bool = False) -> tuple[list[str], list[str]]:
    """Build the rules repository next to ``out`` and the layered demo in ``out``.

    With ``extra_rules``, the scale test's extra rules are a fourth source.
    Return the committed and open files of the change.
    """
    base, change = DEMO / "base", DEMO / "change"
    demo_rules = base / RULES_DIR
    rules_repo = out.parent / RULES_REPO
    if out.resolve() == rules_repo.resolve():
        raise SystemExit(
            f"--out can't be named {RULES_REPO}: that is the rules repository."
        )
    check_layers(demo_rules)
    committed, uncommitted = split_change(base, change)
    prepare_out(out)
    build_rules_repo(rules_repo, demo_rules, extra_rules)
    init_repo(out)
    project = [
        path for path in files_under(base) if not path.startswith(f"{RULES_DIR}/")
    ]
    copy_files(base, out, project)
    copy_files(demo_rules, out / RULES_DIR, rule_files(OWN_RULES))
    (out / ".codetenet" / "config.toml").write_text(
        config_text(extra_rules), encoding="utf-8", newline="\n"
    )
    sync_rules(out)
    commit_all(out, BASE_MESSAGE)
    apply_change(out, committed, uncommitted)
    tag_update(rules_repo)
    return committed, uncommitted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--layered",
        action="store_true",
        help="build the demo with shared rule sets, and its rules repository",
    )
    parser.add_argument(
        "--extra-rules",
        action="store_true",
        help="with --layered: add demo/extra-rules/ as a fourth source, extra",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="folder to build (default: build/demo-repo, or build/demo-repo-layered "
        "with --layered; the rules repository goes next to it as demo-rules)",
    )
    args = parser.parse_args()
    if args.extra_rules and not args.layered:
        parser.error("--extra-rules needs --layered")
    if shutil.which("git") is None:
        print("git is not installed or not on the PATH.", file=sys.stderr)
        return 2
    if args.layered:
        out = args.out or LAYERED_OUT
        committed, uncommitted = build_layered(out, args.extra_rules)
        tags = f"{FIRST_TAG} and {UPDATE_TAG}"
        print(f"Built {out.parent / RULES_REPO} with the tags {tags}.")
        print(f"Built {out} on branch {BRANCH}, its rule sets synced at {FIRST_TAG}.")
    else:
        out = args.out or DEFAULT_OUT
        committed, uncommitted = build(out)
        print(f"Built {out} on branch {BRANCH}.")
    print(f"Committed on the branch ({len(committed)}):")
    for path in committed:
        print(f"  {path}")
    print(f"Left uncommitted ({len(uncommitted)}):")
    for path in uncommitted:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
