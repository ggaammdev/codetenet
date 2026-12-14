"""Check the built packages before they are published.

Fails when the source package or the wheel holds an internal file, the demo or
the tests, or when it lacks the codetenet package. Prints each bad path.

Usage: python scripts/check_dist.py [DIST_DIR]   (default: dist)
"""

import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

INTERNAL_FILES = frozenset(
    {"PLAN.md", "CLAUDE.md", "CLAUDE.local.md", ".mcp.json", ".codetenet-dev.env"}
)
INTERNAL_FOLDERS = frozenset({"internal", ".claude", "build"})
UNPACKAGED_FOLDERS = frozenset({"demo", "tests"})

SDIST_PACKAGE = "src/codetenet/__init__.py"
WHEEL_PACKAGE = "codetenet/__init__.py"


def member_problem(member: str) -> str | None:
    """Return why ``member``, a path inside a package, must not be there, or None."""
    parts = PurePosixPath(member).parts
    if parts and parts[-1] in INTERNAL_FILES:
        return "an internal file"
    for part in parts:
        if part in INTERNAL_FOLDERS:
            return f"inside the internal folder {part}/"
        if part in UNPACKAGED_FOLDERS:
            return f"inside {part}/, which is not packaged"
    return None


def package_members(path: Path) -> list[str]:
    """Return the paths inside a wheel, or inside a source package's top folder."""
    if path.name.endswith(".whl"):
        with zipfile.ZipFile(path) as wheel:
            return wheel.namelist()
    with tarfile.open(path, "r:gz") as sdist:
        names = sdist.getnames()
    # A source package keeps everything under one folder, codetenet-<version>/.
    stripped = (PurePosixPath(name).parts[1:] for name in names)
    return [PurePosixPath(*parts).as_posix() for parts in stripped if parts]


def check_package(path: Path, required: str) -> list[str]:
    """Return the problems in one package; print what was checked if none."""
    members = package_members(path)
    problems = [
        f"{path.name}: {member}: {reason}"
        for member in members
        if (reason := member_problem(member)) is not None
    ]
    if required not in members:
        problems.append(f"{path.name}: {required} is missing: codetenet is not in it")
    if not problems:
        print(
            f"{path.name}: {len(members)} files, no internal files, "
            f"no demo/ or tests/, has {required}"
        )
    return problems


def main(argv: list[str]) -> int:
    """Check the one wheel and one source package in the folder ``argv[0]``."""
    dist_dir = Path(argv[0]) if argv else Path("dist")
    wheels = sorted(dist_dir.glob("*.whl"))
    sdists = sorted(dist_dir.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        print(
            f"Expected one wheel and one source package in {dist_dir.as_posix()}, "
            f"found {len(wheels)} and {len(sdists)}. "
            "Delete the folder and run uv build again."
        )
        return 1
    print(
        f"Checking {sdists[0].name} and {wheels[0].name} for internal files "
        f"({', '.join(sorted(INTERNAL_FILES))}, "
        f"{', '.join(f'{name}/' for name in sorted(INTERNAL_FOLDERS))}), "
        "demo/ and tests/, and for the codetenet package."
    )
    problems = check_package(sdists[0], SDIST_PACKAGE)
    problems += check_package(wheels[0], WHEEL_PACKAGE)
    for problem in problems:
        print(problem)
    if problems:
        print(
            f"Package contents check failed: {len(problems)} problem(s). Fix the "
            "[tool.hatch.build] settings in pyproject.toml and run uv build again."
        )
        return 1
    print("Package contents check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
