# SPDX-License-Identifier: GPL-3.0-or-later
"""Savia's leaf drawn in braille with 24-bit colour (port of Yeicob's demo)."""

import re
import time

import pytest

from asistente import hoja_svg
from asistente.hoja import STATES, Hoja, thinking_order

LEAF = hoja_svg.load()
_ESC = re.compile(r"\x1b\[[0-9;]*m")


def _visible(line):
    return _ESC.sub("", line)


@pytest.mark.parametrize(("rows", "cols"), [(20, 35), (16, 28)])
def test_frame_has_the_rows_and_width_asked(rows, cols):
    leaf = Hoja(LEAF, rows)
    assert leaf.width == cols
    for state in STATES:
        lines = leaf.frame(state, 1.2, 0.7)
        assert len(lines) == rows
        for line in lines:
            text = _visible(line)
            assert len(text) == cols
            assert all(ch == " " or 0x2800 <= ord(ch) <= 0x28FF for ch in text)


def test_still_image_is_the_same_every_time():
    leaf = Hoja(LEAF, 20)
    assert leaf.still("pensando") == leaf.still("pensando")
    assert leaf.still("reposo") != leaf.still("escuchando")


def test_listening_lights_the_veins_with_the_level():
    flash = "38;2;255;179;71"
    quiet = "".join(Hoja(LEAF, 20).frame("escuchando", 1.0, 0.0))
    loud = "".join(Hoja(LEAF, 20).frame("escuchando", 1.0, 1.0))
    assert loud.count(flash) > quiet.count(flash)


def test_thinking_jumps_from_vein_to_vein_in_the_n_times_3_order():
    assert thinking_order(10) == [0, 3, 6, 9, 2, 5, 8, 1, 4, 7]


def test_unknown_state_draws_like_rest():
    leaf = Hoja(LEAF, 20)
    assert leaf.still("otro") == leaf.still("reposo")


def test_drawing_a_frame_is_fast():
    leaf = Hoja(LEAF, 20)
    start = time.perf_counter()
    for i in range(100):
        leaf.frame("hablando", i / 30, 0.8)
    assert (time.perf_counter() - start) / 100 < 0.005


def _rgb(hex_colour):
    return ";".join(str(int(hex_colour[i : i + 2], 16)) for i in (1, 3, 5))


def test_terminal_colours_read_on_the_dark_background():
    text = "".join(Hoja(LEAF, 20).still("reposo"))
    assert f"38;2;{_rgb('#A04400')}m" in text  # unlit veins, midrib and nodes
    assert f"38;2;{_rgb('#7A3300')}m" in text  # outline
    assert f"38;2;{_rgb('#5BBF4A')}m" in text  # stem, unchanged
    for old in ("#4A2200",):
        assert f"38;2;{_rgb(old)}m" not in text


def test_states_still_look_different_from_each_other():
    leaf = Hoja(LEAF, 20)
    images = {state: "".join(leaf.still(state)) for state in STATES}
    assert len(set(images.values())) == len(STATES)
    assert f"38;2;{_rgb('#FFB347')}m" in images["escuchando"]  # flash, unchanged
    assert f"38;2;{_rgb('#FF6B00')}m" in images["reposo"]  # sap pulse, unchanged


def test_rest_breathing_stays_visible_against_the_unlit_veins():
    leaf = Hoja(LEAF, 20)
    breathing = "".join(leaf.frame("reposo", 0.5, 0.0))  # sin(0.5 * 1.6) > 0: the midrib breathes
    assert f"38;2;{_rgb('#D05800')}m" in breathing
