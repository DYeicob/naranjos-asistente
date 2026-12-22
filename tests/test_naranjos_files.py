# SPDX-License-Identifier: GPL-3.0-or-later
"""Files the NaranjOS package installs: launcher, desktop entry, icon and Hyprland shortcut."""

import configparser
import xml.etree.ElementTree as ET  # nosec B405 - parses our own icon, not untrusted data
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NARANJOS = ROOT / "naranjos"
WINDOW = (
    "foot --hold --app-id=naranjos-asistente --title=Savia"
    " -o font=monospace:size=8 -o colors-dark.alpha=1.0 -W 90x36 naranjos-asistente"
)  # 36 lines: room for the 16-line leaf; opaque (foot 1.28 key), so the leaf reads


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


def test_icon_is_the_savia_leaf_on_a_dark_rounded_square():
    text = (NARANJOS / "savia-icono.svg").read_text(encoding="utf-8")
    root = ET.fromstring(text)  # nosec B314 - our own file
    assert root.tag.endswith("svg") and root.get("viewBox") == "0 0 512 512"
    assert "<title>Savia</title>" in text
    ids = {el.get("id") for el in root.iter()}
    leaf_ids = {"contorno", "tallo", "nervio", "nodo-nervio"}
    leaf_ids |= {f"vena-{i}" for i in range(10)} | {f"nodo-{i}" for i in range(10)}
    assert leaf_ids <= ids  # same ids as the animated leaf
    assert 'id="fondo"' in text and 'fill="#121212"' in text and 'rx="112"' in text


def test_svgs_carry_no_metadata():
    for path in (NARANJOS / "savia-icono.svg", ROOT / "src" / "asistente" / "savia-hoja.svg"):
        text = path.read_text(encoding="utf-8")
        assert "<metadata" not in text and "c2pa" not in text.lower(), path


def test_png_icons_have_their_size():
    for size in (48, 128, 256):
        data = (NARANJOS / "iconos" / f"naranjos-asistente-{size}.png").read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert int.from_bytes(data[16:20], "big") == int.from_bytes(data[20:24], "big") == size


def test_window_rule_leaves_the_size_to_foot():
    # Hyprland 0.57 ignores "60% 70%" and would let a working size override foot's -W 90x36,
    # which is what fits the 16-line leaf: the rule only floats and centres the window.
    lua = (NARANJOS / "asistente.lua").read_text(encoding="utf-8")
    rule = lua[lua.index("hl.window_rule") :]
    assert "float  = true" in rule and "center = true" in rule
    assert "size" not in rule
