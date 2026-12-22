# SPDX-License-Identifier: GPL-3.0-or-later
"""The script that writes the NaranjOS recipe (PKGBUILD) from uv.lock."""

import importlib.util
import subprocess  # nosec B404 - only runs bash -n on a generated file
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "receta_naranjos", ROOT / "scripts" / "receta_naranjos.py"
)
rn = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rn)

H = "a" * 64


def _w(name: str) -> dict:
    return {"url": f"https://files.pythonhosted.org/packages/x/{name}", "hash": f"sha256:{H}"}


def _entry(*names: str, sdist: bool = True) -> dict:
    entry = {"name": "demo", "version": "1.0", "wheels": [_w(n) for n in names]}
    if sdist:
        entry["sdist"] = {"url": "https://files.pythonhosted.org/demo-1.0.tar.gz"}
    return entry


TAGS = rn.target_tags()


def test_prefers_the_cpython_314_manylinux_wheel():
    entry = _entry(
        "demo-1.0-cp314-cp314-win_amd64.whl",
        "demo-1.0-cp314-cp314t-manylinux_2_28_x86_64.whl",
        "demo-1.0-cp314-cp314-macosx_14_0_arm64.whl",
        "demo-1.0-cp313-cp313-manylinux_2_28_x86_64.whl",
        "demo-1.0-cp314-cp314-manylinux_2_28_aarch64.whl",
        "demo-1.0-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
        "demo-1.0-cp39-abi3-manylinux_2_17_x86_64.whl",
    )
    assert rn.pick_wheel(entry, TAGS)["filename"] == (
        "demo-1.0-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
    )


def test_falls_back_to_abi3_then_pure_python():
    abi3 = _entry("demo-1.0-cp39-abi3-manylinux2014_x86_64.whl", "demo-1.0-py3-none-any.whl")
    assert rn.pick_wheel(abi3, TAGS)["filename"] == "demo-1.0-cp39-abi3-manylinux2014_x86_64.whl"
    pure = _entry("demo-1.0-py3-none-any.whl")
    picked = rn.pick_wheel(pure, TAGS)
    assert picked == {
        "filename": "demo-1.0-py3-none-any.whl",
        "url": "https://files.pythonhosted.org/packages/x/demo-1.0-py3-none-any.whl",
        "sha256": H,
    }


def test_rejects_a_glibc_newer_than_naranjos():
    with pytest.raises(rn.RecipeError, match="demo 1.0"):
        rn.pick_wheel(_entry("demo-1.0-cp314-cp314-manylinux_2_45_x86_64.whl"), TAGS)


def test_rejects_a_package_with_only_an_sdist():
    with pytest.raises(rn.RecipeError, match="demo 1.0"):
        rn.pick_wheel(_entry(), TAGS)


def test_runtime_packages_follow_markers_and_skip_dev_tools():
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    names = {(e["name"], e["version"]) for e in rn.runtime_packages(lock, "naranjos-asistente")}
    by_name = {n for n, _ in names}
    assert ("numpy", "2.5.5") in names and ("numpy", "2.4.6") not in names
    assert {"faster-whisper", "piper-tts", "onnxruntime", "sounddevice", "hf-xet"} <= by_name
    assert {"secretstorage", "jeepney"} <= by_name  # keyring on Linux
    assert not {"pytest", "ruff", "bandit", "pip-audit"} & by_name  # dev only
    assert len(names) == 38  # the 0.1.0 set minus av (FFmpeg stays out of NaranjOS)
    assert "av" not in by_name  # faster-whisper only needs it to decode files: a stand-in ships
    assert not {"pywin32-ctypes", "colorama", "importlib-metadata"} & by_name  # other platforms


def test_every_runtime_package_has_a_wheel_for_naranjos():
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    for entry in rn.runtime_packages(lock, "naranjos-asistente"):
        rn.pick_wheel(entry, TAGS)  # raises if one is missing


@pytest.mark.skipif(sys.platform == "win32", reason="bash -n checks a NaranjOS recipe")
def test_rendered_pkgbuild_is_valid_bash_and_pins_everything(tmp_path):
    wheels = [
        {
            "filename": "demo-1.0-py3-none-any.whl",
            "url": "https://x/demo-1.0-py3-none-any.whl",
            "sha256": H,
        },
    ]
    text = rn.render(
        "0.1.0",
        wheels,
        tarball_url="https://github.com/x/y/archive/v0.1.0.tar.gz",
        tarball_sha256="b" * 64,
    )
    path = tmp_path / "PKGBUILD"
    path.write_text(text, encoding="utf-8")
    subprocess.run(["bash", "-n", str(path)], check=True)  # nosec B603 B607
    assert "pkgname=naranjos-asistente" in text and "pkgver=0.1.0" in text
    assert "license=('GPL-3.0-or-later')" in text
    assert "'python>=3.14' 'python<3.15'" in text
    assert "'llama.cpp'" in text and "'portaudio'" in text
    # Reminders and quick commands use these when present and name the package when missing.
    for opt in ("libnotify", "wireplumber", "playerctl", "brightnessctl", "gtk3"):
        assert f"'{opt}: " in text.split("optdepends=(")[1].split(")\n")[0], opt
    assert "noextract=('demo-1.0-py3-none-any.whl')" in text
    assert f"'{'b' * 64}'" in text and f"'{H}'" in text
    assert "demo-1.0-py3-none-any.whl " + H in text  # the installer's own list
    assert "SKIP" not in text and "pip install" not in text
    for installed in (
        "/usr/bin/naranjos-asistente",
        "/usr/share/applications/naranjos-asistente.desktop",
        "/usr/share/icons/hicolor/scalable/apps/naranjos-asistente.svg",
        "/usr/share/icons/hicolor/48x48/apps/naranjos-asistente.png",
        "/usr/share/icons/hicolor/128x128/apps/naranjos-asistente.png",
        "/usr/share/icons/hicolor/256x256/apps/naranjos-asistente.png",
        "/usr/share/naranjos/hypr/asistente.lua",
    ):
        assert f'"$pkgdir{installed}"' in text, installed
    assert "naranjos/savia-icono.svg" in text  # the icon, not the animation's leaf
    assert 'cp -r naranjos/av "$site/"' in text
    assert (
        'ln -s naranjos-asistente "$pkgdir/usr/bin/savia"' in text
    )  # the Savia alias  # the stand-in for the left-out av wheel
