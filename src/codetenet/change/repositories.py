"""Local repositories named with ``--repo PATH``, for ``survey`` and ``rules try``.

Each PATH is absolute or relative to the current folder and must be the root
folder of a git repository. A repository is named by the last part of its
path, so two repositories with the same name are refused. Nothing is fetched
and nothing is written inside them.
"""

from collections.abc import Sequence
from pathlib import Path

from codetenet.change import git
from codetenet.errors import CodeTenetError

PASS_ROOTS = (
    "Pass the root folder of a local clone of each repository, absolute or "
    "relative to the current folder."
)


def repository_root(start: Path, path: Path) -> Path:
    """Return the root folder that ``path`` (relative to ``start``) names.

    Raises ``CodeTenetError`` saying what to do when it doesn't exist, is a
    file, is not in a git repository, or is inside one but not its root.
    """
    folder = (start / path).resolve()
    if not folder.exists():
        raise CodeTenetError(f"--repo {path}: {folder} does not exist. {PASS_ROOTS}")
    if not folder.is_dir():
        raise CodeTenetError(f"--repo {path}: {folder} is a file. {PASS_ROOTS}")
    root, said = git.top_level(folder)
    if root is None:
        raise CodeTenetError(
            f"--repo {path}: {folder} is not a git repository ({said}). "
            f"{PASS_ROOTS} Clone a repository first if there is no local clone."
        )
    if not root.samefile(folder):
        raise CodeTenetError(
            f"--repo {path}: {folder} is not the root folder of a git repository: "
            f"it is inside {root}. Pass the root folder of each repository, the "
            f"one that holds .git, for example --repo {root}."
        )
    return folder


def check_names(roots: Sequence[Path]) -> None:
    """Raise when a repository is named twice or two have the same name.

    Names are compared without regard to case. Two paths to the same folder,
    such as ``repo-a`` and ``REPO-A`` on a disk that ignores case, name one
    repository twice.
    """
    seen: dict[str, Path] = {}
    for root in roots:
        key = root.name.casefold()
        if key not in seen:
            seen[key] = root
        elif seen[key].samefile(root):
            raise CodeTenetError(
                f"The repository {root} is named twice. Name each repository once, "
                "with one --repo PATH."
            )
        else:
            raise CodeTenetError(
                f"Two repositories have the same name, {root.name}: {seen[key]} "
                f"and {root}. CodeTenet names each repository by the last part of "
                "its path, so rename the folder of one clone (or clone it again "
                "into a folder with another name) and try again."
            )
