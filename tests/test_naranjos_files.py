# SPDX-License-Identifier: GPL-3.0-or-later
"""Files the NaranjOS package installs: launcher, desktop entry, icon and Hyprland shortcut."""

import configparser
import xml.etree.ElementTree as ET  # nosec B405 - parses our own icon, not untrusted data
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NARANJOS = ROOT / "naranjos"
WINDOW = "foot --hold --app-id=naranjos-asistente --title=Savia naranjos-asistente"


def test_launcher_isolates_python_and_uses_its_own_packages():
    lines = (NARANJOS / "naranjos-asistente").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#!/usr/bin/python3 -IS"  # no user site, no PYTHONPATH, no system site
    text = "\n".join(lines)
    assert '"/usr/lib/naranjos-asistente/site-packages"' in text
    assert "from asistente.cli import main" in text


def test_desktop_entry_opens_the_assistant_in_a_foot_window():
    entry = configparser.ConfigParser(interpolation=None)
    entry.optionxform = str
    entry.read(NARANJOS / "naranjos-asistente.desktop", encoding="utf-8")
    main = entry["Desktop Entry"]
    assert main["Type"] == "Application"
    assert main["Name"] == "Savia" and main["Name[en]"] == "Savia"
    assert main["Exec"] == WINDOW
    assert main["Icon"] == "naranjos-asistente"
    assert main["Terminal"] == "false"
    assert "--escucha" in entry["Desktop Action escucha"]["Exec"]
    assert "Oye Savia" in entry["Desktop Action escucha"]["Name"]
    for section in entry.sections():
        assert "--title=Savia " in entry[section]["Exec"], section


def test_hyprland_shortcut_is_super_a_and_never_listens():
    text = (NARANJOS / "asistente.lua").read_text(encoding="utf-8")
    assert f'hl.bind("SUPER + A", hl.dsp.exec_cmd("{WINDOW}"))' in text
    assert 'class = "^naranjos-asistente$"' in text
    assert "--escucha" not in text.split("hl.bind", 1)[1]


def test_icon_is_svg_in_naranjos_colours():
    text = (NARANJOS / "naranjos-asistente.svg").read_text(encoding="utf-8")
    root = ET.fromstring(text)  # nosec B314 - our own file
    assert root.tag.endswith("svg")
    assert "#ff8700" in text and "#121212" in text
    assert "<title>Savia</title>" in text
