"""Build the team demo: the demo's three services as three git repositories.

make_demo_repo.py --team calls build_team(). Each service repository holds its
service of demo/base/ under the same path as in the demo, for example
services/orders-py/, without the demo's rules, plus the files of
demo/team/<repository>/. Those add code in which two practices outside the 12
rules are followed in two ways by two of the services; demo/team-expected.json
names them. A file there with the path of a base file replaces it and only adds
lines to it, such as the lines that register a planted middleware in the app.
Next to the service repositories, rules/ is an empty git repository where a
team's rule set is drafted.
"""

from dataclasses import dataclass
from pathlib import Path

from demo_build import (
    BUILD,
    DEMO,
    commit_all,
    copy_files,
    files_under,
    init_repo,
    prepare_out,
)

TEAM_OUT = BUILD / "demo-team"
TEAM = DEMO / "team"
BASE = DEMO / "base"
RULES_REPOSITORY = "rules"


@dataclass(frozen=True)
class ServiceRepository:
    """One service of the demo as a repository, and the messages of its commits."""

    name: str
    base_message: str
    team_message: str

    @property
    def service(self) -> str:
        """The service's folder, the same as in the demo."""
        return f"services/{self.name}/"


SERVICE_REPOSITORIES = (
    ServiceRepository(
        "orders-py",
        "Orders service: create, read and cancel orders",
        "Order events, stock holds, the finance export and request IDs",
    ),
    ServiceRepository(
        "billing-java",
        "Billing service: invoices, booked in the ledger",
        "Invoice events, ledger settlements and the finance export",
    ),
    ServiceRepository(
        "web-ts",
        "Web API: carts for the storefront",
        "Correlation IDs, the catalog client and cart events",
    ),
)


def base_files(repository: ServiceRepository) -> list[str]:
    """Return the files of the repository's service in demo/base/."""
    return [path for path in files_under(BASE) if path.startswith(repository.service)]


def adds_lines_only(base: Path, team: Path) -> bool:
    """Whether ``team`` holds every line of ``base``, in the same order."""
    lines = iter(team.read_text(encoding="utf-8").splitlines())
    return all(line in lines for line in base.read_text(encoding="utf-8").splitlines())


def team_files(repository: ServiceRepository) -> list[str]:
    """Return the files of demo/team/<repository>/, which add to its service.

    A file with the path of a file of demo/base/ replaces it. Fails when a file
    lies outside the service's folder, or replaces a file of demo/base/ with
    other than added lines: the base code stays as it is, so the answer key's
    split of the known rules stays true.
    """
    folder = TEAM / repository.name
    files = files_under(folder) if folder.is_dir() else []
    problems = [] if files else ["it holds no file"]
    problems += [
        f"{path} is outside {repository.service}"
        for path in files
        if not path.startswith(repository.service)
    ]
    problems += [
        f"{path} changes or removes lines of the file of demo/base/"
        for path in files
        if (BASE / path).exists() and not adds_lines_only(BASE / path, folder / path)
    ]
    if problems:
        raise SystemExit(
            f"demo/team/{repository.name}/ must add files, or lines to files of "
            f"demo/base/, under {repository.service} only, but "
            f"{'; '.join(problems)}."
        )
    return files


def check_team_folder() -> None:
    """Fail when demo/team/ holds something other than the repositories' folders."""
    expected = {repository.name for repository in SERVICE_REPOSITORIES}
    found = {path.name for path in TEAM.iterdir() if path.name != ".DS_Store"}
    if found != expected:
        raise SystemExit(
            f"demo/team/ must hold exactly the folders {sorted(expected)}, "
            f"one per service repository, and holds {sorted(found)}."
        )


def build_team(out: Path) -> list[tuple[str, str, int, int, list[str]]]:
    """Build the service repositories and the empty rules repository in ``out``.

    Each service repository gets two commits on ``main``: its service of
    demo/base/, then its files of demo/team/. Return, for each, its name, its
    service's folder, how many files came from demo/base/, how many new files
    came from demo/team/, and the files of demo/base/ that demo/team/ adds
    lines to.
    """
    check_team_folder()
    planned = [
        (repository, base_files(repository), team_files(repository))
        for repository in SERVICE_REPOSITORIES
    ]
    prepare_out(out)
    for repository, base, team in planned:
        target = out / repository.name
        target.mkdir()
        init_repo(target)
        copy_files(BASE, target, base)
        commit_all(target, repository.base_message)
        copy_files(TEAM / repository.name, target, team)
        commit_all(target, repository.team_message)
    rules = out / RULES_REPOSITORY
    rules.mkdir()
    init_repo(rules)
    return [
        (
            repository.name,
            repository.service,
            len(base),
            len(set(team) - set(base)),
            sorted(set(team) & set(base)),
        )
        for repository, base, team in planned
    ]


def build_and_report(out: Path) -> None:
    """Build the team demo in ``out`` and say what is in it."""
    built = build_team(out)
    print(f"Built {out}:")
    for name, service, base, new, changed in built:
        added_to = ", ".join(path.removeprefix(service) for path in changed)
        print(
            f"  {name}/: {service}, {base} files of demo/base/ "
            f"and {new} of demo/team/{name}/"
            + (f", which also adds lines to {added_to}" if changed else "")
        )
    print(f"  {RULES_REPOSITORY}/: an empty git repository for rule sets")
