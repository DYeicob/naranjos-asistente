# SPDX-License-Identifier: GPL-3.0-or-later
"""The tiny wheel installer the NaranjOS recipe uses (no pip on the build machine)."""

import hashlib
import importlib.util
import zipfile
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "instala_wheels", Path(__file__).resolve().parents[1] / "scripts" / "instala_wheels.py"
)
iw = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(iw)


def _wheel(folder: Path, name: str, files: dict[str, bytes]) -> tuple[Path, str]:
    path = folder / name
    with zipfile.ZipFile(path, "w") as zf:
        for member, data in files.items():
            zf.writestr(member, data)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _list(tmp_path, entries):
    lista = tmp_path / "wheels.txt"
    lista.write_text("".join(f"{p.name} {h}\n" for p, h in entries), encoding="utf-8")
    return lista


def test_installs_files_and_moves_data_purelib_and_platlib(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    entry = _wheel(
        src,
        "demo-1.0-py3-none-any.whl",
        {
            "demo/__init__.py": b"X = 1\n",
            "demo-1.0.dist-info/METADATA": b"Name: demo\n",
            "demo-1.0.data/purelib/extra.py": b"Y = 2\n",
            "demo-1.0.data/platlib/native.txt": b"so\n",
            "demo-1.0.data/scripts/demo": b"#!python\n",
        },
    )
    target = tmp_path / "site"
    iw.install(_list(tmp_path, [entry]), src, target)
    assert (target / "demo" / "__init__.py").read_bytes() == b"X = 1\n"
    assert (target / "demo-1.0.dist-info" / "METADATA").exists()
    assert (target / "extra.py").read_bytes() == b"Y = 2\n"
    assert (target / "native.txt").exists()
    assert not (target / "demo-1.0.data").exists()
    assert not (target / "demo").joinpath("..", "bin").resolve().exists()


def test_rejects_a_wheel_whose_hash_does_not_match(tmp_path):
    path, _ = _wheel(tmp_path, "demo-1.0-py3-none-any.whl", {"demo.py": b""})
    with pytest.raises(iw.InstallError, match="hash"):
        iw.install(_list(tmp_path, [(path, "0" * 64)]), tmp_path, tmp_path / "site")
    assert not (tmp_path / "site" / "demo.py").exists()


@pytest.mark.parametrize("member", ["../fuera.py", "/etc/fuera.py", "demo/../../fuera.py"])
def test_rejects_paths_that_escape_the_target(tmp_path, member):
    entry = _wheel(tmp_path, "mala-1.0-py3-none-any.whl", {member: b"x"})
    with pytest.raises(iw.InstallError, match="ruta"):
        iw.install(_list(tmp_path, [entry]), tmp_path, tmp_path / "site")
    assert not (tmp_path / "fuera.py").exists()


def test_rejects_a_missing_wheel(tmp_path):
    lista = tmp_path / "wheels.txt"
    lista.write_text("no-esta-1.0-py3-none-any.whl " + "a" * 64 + "\n", encoding="utf-8")
    with pytest.raises(iw.InstallError, match="no-esta"):
        iw.install(lista, tmp_path, tmp_path / "site")
