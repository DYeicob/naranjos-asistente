# SPDX-License-Identifier: GPL-3.0-or-later
"""Every source file states its license, and the license text ships with the project."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPDX = "SPDX-License-Identifier: GPL-3.0-or-later"
SOURCES = ("src", "tests", "scripts", "pruebas")
SUFFIXES = {".py", ".sh", ".ps1"}


def _sources() -> list[Path]:
    return sorted(
        p for d in SOURCES for p in (ROOT / d).rglob("*") if p.suffix in SUFFIXES and p.is_file()
    )


def test_every_source_file_has_spdx_header():
    missing = [
        str(p.relative_to(ROOT))
        for p in _sources()
        if SPDX not in "\n".join(p.read_text(encoding="utf-8").splitlines()[:3])
    ]
    assert missing == []


def test_license_file_is_gpl3():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text
    assert "Version 3, 29 June 2007" in text
    assert "END OF TERMS AND CONDITIONS" in text


def test_pyproject_declares_license():
    assert 'license = "GPL-3.0-or-later"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
