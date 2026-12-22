# SPDX-License-Identifier: GPL-3.0-or-later
"""The leaf in the terminal: when it is drawn, where, how often, and how the terminal is left."""

import os
import re

import pytest

from asistente import ventana
from asistente.ventana import NullVentana, Ventana, abrir

SAVE, RESTORE = "\x1b7", "\x1b8"
GOOD_ENV = {"COLORTERM": "truecolor", "TERM": "foot"}


class Stream:
    def __init__(self, tty=True, encoding="utf-8", fail_on=None):
        self.out = []
        self._tty, self.encoding, self._fail_on = tty, encoding, fail_on

    def isatty(self):
        return self._tty

    def write(self, text):
        if self._fail_on and self._fail_on in text:
            raise OSError("terminal gone")
        self.out.append(text)

    def flush(self):
        pass

    @property
    def text(self):
        return "".join(self.out)

    def frames(self):
        return sum(chunk.count(SAVE) for chunk in self.out)


def _size(lines, cols=80):
    return lambda: os.terminal_size((cols, lines))


def _open(stream=None, lines=45, cols=80, **kw):
    stream = stream or Stream()
    args = {
        "hoja": True,
        "animacion": True,
        "sin_logo": False,
        "stream": stream,
        "env": GOOD_ENV,
        "platform": "linux",
        "size": _size(lines, cols),
        "start_thread": False,
    }
    args.update(kw)
    return abrir(**args), stream


@pytest.mark.parametrize(
    "kw",
    [
        {"sin_logo": True},
        {"hoja": False},
        {"platform": "win32"},
        {"env": {"TERM": "xterm"}},  # no truecolor announced
        {"env": {"COLORTERM": "256"}},
    ],
)
def test_no_leaf_when_asked_or_not_supported(kw):
    v, _ = _open(**kw)
    assert isinstance(v, NullVentana)


def test_no_leaf_when_output_is_not_a_terminal_or_not_utf8():
    assert isinstance(_open(Stream(tty=False))[0], NullVentana)
    assert isinstance(_open(Stream(encoding="latin-1"))[0], NullVentana)


def test_no_leaf_when_the_svg_cannot_be_read(monkeypatch):
    monkeypatch.setattr(ventana.hoja_svg, "load", lambda: None)
    assert isinstance(_open()[0], NullVentana)


def test_null_window_prints_exactly_like_today():
    printed = []
    v = NullVentana(printed.append)
    v.estado("pensando")
    v.nivel(0.5)
    v.print("hola")
    v.close()
    assert printed == ["hola"]


@pytest.mark.parametrize(("lines", "rows"), [(45, 20), (40, 20), (39, 16), (35, 16), (30, 16)])
def test_leaf_size_follows_the_window_height(lines, rows):
    v, _ = _open(lines=lines)
    assert isinstance(v, Ventana) and v.rows == rows


@pytest.mark.parametrize(("lines", "cols"), [(29, 80), (45, 30), (35, 20)])
def test_leaf_hides_in_a_small_window(lines, cols):
    v, stream = _open(lines=lines, cols=cols)
    v.estado("pensando")
    v.tick(1.0)
    assert v.rows == 0
    assert stream.frames() == 0 and "\u2800" not in stream.text and "\x1b[1;" not in stream.text


def test_frames_are_drawn_above_a_scroll_region():
    v, stream = _open(lines=45)
    v.estado("pensando")
    v.tick(1.0)
    assert "\x1b[22;45r" in stream.text  # 20 rows of leaf + 1 blank line, the rest scrolls
    assert stream.frames() >= 1
    v.print("Son las 11:42.")
    assert stream.out[-1].startswith("Son las 11:42.")


def test_resizing_hides_and_shows_the_leaf():
    sizes = iter([45, 25, 25, 36])
    v, stream = _open(size=lambda: os.terminal_size((80, next(sizes))))
    assert v.rows == 20
    v.estado("pensando")
    v.tick(1.0)  # now 25 lines: hidden, full scroll region back
    assert v.rows == 0 and stream.out[-1].endswith("\x1b[r") or "\x1b[r" in "".join(stream.out[-3:])
    v.tick(1.1)
    v.tick(1.2)  # 36 lines: shown again at 16 rows
    assert v.rows == 16


def test_still_mode_redraws_only_when_the_state_changes():
    v, stream = _open(animacion=False)
    for state in ("escuchando", "pensando", "hablando", "reposo"):
        v.estado(state)
        for i in range(5):
            v.tick(i / 30)
    assert stream.frames() == 4


def test_quiet_rest_draws_once_and_then_stays_still():
    v, stream = _open()
    v.estado("reposo", quieto=True)
    for i in range(20):
        v.tick(i / 8)
    assert stream.frames() == 1


def test_animated_states_keep_sending_the_moving_leaf():
    v, stream = _open()
    v.estado("pensando")
    for i in range(10):
        v.tick(i / 30)
    assert stream.frames() >= 8  # the thinking pulse moves almost every tick


def test_frame_rate_is_30_when_active_and_8_at_rest():
    v, _ = _open()
    v.estado("escuchando")
    assert v.interval() == pytest.approx(1 / 30)
    v.estado("reposo")
    assert v.interval() == pytest.approx(1 / 8)


def test_closing_restores_the_terminal_even_after_an_error():
    v, stream = _open()
    with pytest.raises(RuntimeError), v:
        v.estado("pensando")
        v.tick(1.0)
        raise RuntimeError("boom")
    tail = "".join(stream.out[-2:])
    assert "\x1b[r" in tail and "\x1b[?25h" in tail and "\x1b[0m" in tail


def test_a_drawing_error_turns_the_leaf_off_and_text_still_prints():
    stream = Stream(fail_on=SAVE)
    v, _ = _open(stream)
    v.estado("pensando")
    v.tick(1.0)  # drawing fails: leaf off
    assert v.rows == 0
    v.print("sigo aquí")
    assert stream.out[-1].startswith("sigo aquí")


def test_level_is_kept_between_0_and_1():
    v, _ = _open()
    v.nivel(7.0)
    assert v.level <= 1.0
    v.nivel(-1)
    assert v.level >= 0.0


def test_rms_maps_to_a_0_to_1_level():
    assert ventana.rms_to_level(0) == 0.0
    assert ventana.rms_to_level(10 ** (-50 / 20)) == pytest.approx(0.0)
    assert ventana.rms_to_level(10 ** (-30 / 20)) == pytest.approx(0.5)
    assert ventana.rms_to_level(1.0) == 1.0


def test_speaking_uses_the_level_of_the_voice_as_it_plays(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(ventana.time, "monotonic", lambda: now[0])
    v, _ = _open()
    v.voz([0.0, 10 ** (-10 / 20)], 0.03)  # silence, then loud
    v.estado("hablando")
    assert v.speech_level() == 0.0
    now[0] += 0.04
    assert v.speech_level() == pytest.approx(1.0)
    now[0] += 1.0  # past the end
    assert v.speech_level() == 0.0


def test_null_window_ignores_speech_levels():
    NullVentana().voz([0.5], 0.03)


def test_the_leaf_is_built_once_per_size(monkeypatch):
    built = []
    real = ventana.Hoja

    def counting(leaf, rows):
        built.append(rows)
        return real(leaf, rows)

    monkeypatch.setattr(ventana, "Hoja", counting)
    v, _ = _open()
    v.estado("hablando")
    for i in range(10):
        v.tick(i / 30)
    assert built == [20]


def _sizes(*lines):
    seq = iter(lines)
    last = [lines[-1]]

    def size():
        last[0] = next(seq, last[0])
        return os.terminal_size((80, last[0]))

    return size


def test_hiding_on_shrink_keeps_the_conversation_and_the_cursor():
    v, stream = _open(size=_sizes(45, 25))
    stream.out.clear()
    v.tick(1.0)  # 25 lines: hidden
    hide = stream.text
    assert "\x1b[2K" not in hide and "\x1b[J" not in hide  # nothing erased
    assert hide.startswith(SAVE) and hide.endswith(RESTORE) and "\x1b[r" in hide


def test_showing_again_keeps_the_cursor_and_only_moves_the_top_lines():
    v, stream = _open(size=_sizes(45, 25, 45))
    v.tick(1.0)  # hidden
    stream.out.clear()
    v.tick(1.1)  # shown again
    show = stream.out[0]
    assert show.startswith(SAVE) and show.endswith(RESTORE)
    assert "\x1b[1;21r\x1b[21;1H" + "\n" * 21 in show  # only the leaf's lines scroll away
    assert "\x1b[22;45r" in show


def test_only_changed_rows_are_sent_to_the_terminal():
    v, stream = _open()
    v.estado("reposo")
    v.tick(0.0)
    first = stream.out[-1]
    assert first.count("\x1b[") > 20  # the first frame draws every row
    stream.out.clear()
    v.tick(0.0)  # same instant: nothing changed, nothing sent
    assert stream.out == []
    v.tick(0.9)  # the rest pulse moved up the midrib: a few rows only
    rows_sent = len(re.findall(r"\x1b\[\d+;1H", "".join(stream.out)))
    assert 0 < rows_sent < 20


def test_a_resize_redraws_every_row_again():
    v, stream = _open(size=_sizes(45, 45, 46))
    v.estado("reposo")
    v.tick(0.0)  # 45 lines: full frame
    stream.out.clear()
    v.tick(0.0)  # 46 lines now: full frame again, even though the leaf did not change
    assert len(re.findall(r"\x1b\[\d+;1H\x1b\[K?", "".join(stream.out))) >= 20
