"""Smoke test for scripts/check_dist.py with tiny handmade packages."""

import importlib.util
import io
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "check_dist", ROOT / "scripts" / "check_dist.py"
)
check_dist = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_dist)


def make_packages(dist, sdist_files, wheel_files):
    dist.mkdir()
    with tarfile.open(dist / "codetenet-0.1.0.tar.gz", "w:gz") as sdist:
        for name in ["pyproject.toml", *sdist_files]:
            info = tarfile.TarInfo(f"codetenet-0.1.0/{name}")
            info.size = 1
            sdist.addfile(info, io.BytesIO(b"x"))
    with zipfile.ZipFile(dist / "codetenet-0.1.0-py3-none-any.whl", "w") as wheel:
        for name in ["codetenet-0.1.0.dist-info/METADATA", *wheel_files]:
            wheel.writestr(name, "x")


def test_clean_packages_pass(tmp_path, capsys):
    make_packages(
        tmp_path / "dist", ["src/codetenet/__init__.py"], ["codetenet/__init__.py"]
    )
    assert check_dist.main([str(tmp_path / "dist")]) == 0
    assert "Package contents check passed." in capsys.readouterr().out


def test_bad_packages_fail_and_name_each_path(tmp_path, capsys):
    sdist_files = ["src/codetenet/__init__.py", "PLAN.md", "demo/expected.json"]
    sdist_files += ["internal/launch/notes.md", ".claude/settings.json"]
    make_packages(tmp_path / "dist", sdist_files, ["tests/test_cli.py"])
    assert check_dist.main([str(tmp_path / "dist")]) == 1
    out = capsys.readouterr().out
    for bad in sdist_files[1:] + ["tests/test_cli.py", "codetenet/__init__.py"]:
        assert bad in out
    assert "Package contents check failed: 6 problem(s)." in out
