# SPDX-License-Identifier: GPL-3.0-or-later
"""The PyPI package: pins match uv.lock, one version everywhere, and only the code ships."""

from __future__ import annotations

import shutil
import subprocess  # nosec B404 - runs `uv build` with an argument list
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest
from packaging.requirements import Requirement

import asistente

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
LOCK = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
NAME = "naranjos-asistente"


def _lock_entry(name: str) -> dict:
    return next(p for p in LOCK["package"] if p["name"] == name)


def _locked_direct_pins() -> set[tuple[str, str, str]]:
    """(name, version, marker) of every direct dependency as uv.lock resolved it."""
    pins = set()
    for dep in _lock_entry(NAME)["dependencies"]:
        version = dep.get("version") or _lock_entry(dep["name"])["version"]
        pins.add((dep["name"], version, dep.get("marker", "")))
    return pins


def _declared_pins() -> set[tuple[str, str, str]]:
    pins = set()
    for line in PYPROJECT["project"]["dependencies"]:
        req = Requirement(line)
        specs = list(req.specifier)
        assert len(specs) == 1 and specs[0].operator == "==", f"{line}: usa una versión exacta (==)"
        marker = str(req.marker).replace('"', "'") if req.marker else ""
        pins.add((req.name, specs[0].version, marker))
    return pins


def test_project_is_named_for_pypi_with_a_console_command():
    project = PYPROJECT["project"]
    assert project["name"] == NAME
    assert project["scripts"] == {NAME: "asistente.cli:main"}


def test_dependencies_match_uv_lock():
    assert _declared_pins() == _locked_direct_pins()


def test_version_matches_package():
    assert PYPROJECT["project"]["version"] == asistente.__version__ == "0.1.5"


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv to build")
def test_built_wheel_and_sdist_contain_only_the_package(tmp_path):
    subprocess.run(  # nosec B603 B607 - fixed argument list, uv from PATH
        ["uv", "build", "--quiet", "--out-dir", str(tmp_path), str(ROOT)],
        check=True,
    )
    wheel = tmp_path / "naranjos_asistente-0.1.5-py3-none-any.whl"
    sdist = tmp_path / "naranjos_asistente-0.1.5.tar.gz"
    assert wheel.is_file() and sdist.is_file()

    tops = {n.split("/")[0] for n in zipfile.ZipFile(wheel).namelist()}
    assert tops == {"asistente", "naranjos_asistente-0.1.5.dist-info"}
    assert "asistente/savia-hoja.svg" in zipfile.ZipFile(wheel).namelist()  # leaf data file
    licenses = {n for n in zipfile.ZipFile(wheel).namelist() if "/licenses/" in n and n[-1] != "/"}
    assert {Path(n).name for n in licenses} == {"LICENSE", "NOTICE"}

    with tarfile.open(sdist) as tar:
        names = {n.split("/", 1)[1] for n in tar.getnames() if "/" in n}
    tops = {n.split("/")[0] for n in names}
    assert {"src", "tests", "LICENSE", "NOTICE", "README.md", "pyproject.toml"} <= tops
    assert "src/asistente/savia-hoja.svg" in names
    assert not tops & {"pruebas", "docs", "naranjos", "scripts", "CLAUDE.md", ".local-context"}
