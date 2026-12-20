# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

from asistente.paths import data_dir


def test_override_wins_everywhere(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path / "aqui"))
    assert data_dir(platform="win32") == tmp_path / "aqui"
    assert data_dir(platform="linux") == tmp_path / "aqui"


def test_windows_uses_appdata(tmp_path, monkeypatch):
    monkeypatch.delenv("ASISTENTE_HOME", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    path = data_dir(platform="win32")
    assert path == tmp_path / "Roaming" / "asistente"
    assert path.is_dir()


def test_linux_uses_xdg_data_home_and_is_private(tmp_path, monkeypatch):
    monkeypatch.delenv("ASISTENTE_HOME", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    path = data_dir(platform="linux")
    assert path == tmp_path / "share" / "asistente"
    if sys.platform != "win32":  # Windows has no POSIX permission bits to check
        assert path.stat().st_mode & 0o077 == 0


def test_linux_default_is_local_share(tmp_path, monkeypatch):
    monkeypatch.delenv("ASISTENTE_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert data_dir(platform="linux") == tmp_path / ".local" / "share" / "asistente"
