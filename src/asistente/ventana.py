# SPDX-License-Identifier: GPL-3.0-or-later
"""Savia's leaf at the top of her terminal window, with the conversation scrolling below.

The leaf is only drawn on a UTF-8 terminal that announces 24-bit colour (``COLORTERM``), not on
Windows, and only if the window is big enough. Otherwise ``abrir`` returns a ``NullVentana`` that
prints exactly like before. Everything the assistant writes goes through ``print`` so text and
leaf never mix; any error while drawing turns the leaf off and the assistant carries on.
"""

from __future__ import annotations

import contextlib
import math
import os
import sys
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any, Self, TextIO

from asistente import hoja_svg
from asistente.hoja import Hoja

SAVE, RESTORE = "\x1b7", "\x1b8"
RESET = "\x1b[0m\x1b[?25h"
ACTIVE_FPS, REST_FPS = 30, 8
QUIET_INTERVAL = 0.25  # still leaf: only look for a window resize
_SMOOTH = 0.25


def rows_for(lines: int) -> int:
    """Height of the leaf for a window ``lines`` tall: 20, 16 or 0 (hidden)."""
    if lines >= 40:
        return 20
    if lines >= 30:
        return 16
    return 0


def rms_to_level(rms: float) -> float:
    """Map a block RMS (float audio, -1..1) to 0..1: -50 dBFS is 0, -10 dBFS is 1."""
    if rms <= 0:
        return 0.0
    return min(1.0, max(0.0, (20 * math.log10(rms) + 50) / 40))


class NullVentana:
    """No leaf: prints like today and ignores states."""

    rows = 0

    def __init__(self, print_fn: Callable[..., Any] = print) -> None:
        self._print = print_fn

    def estado(self, name: str, quieto: bool = False) -> None:
        pass

    def nivel(self, value: float) -> None:
        pass

    def voz(self, levels: list[float], step: float) -> None:
        pass

    def print(self, *values: object, **kw: Any) -> None:
        self._print(*values, **kw)

    def close(self) -> None:
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def abrir(
    *,
    hoja: bool = True,
    animacion: bool = True,
    sin_logo: bool = False,
    stream: TextIO | None = None,
    env: Mapping[str, str] | None = None,
    platform: str | None = None,
    size: Callable[[], os.terminal_size] | None = None,
    start_thread: bool = True,
    print_fn: Callable[..., Any] = print,
) -> NullVentana | Ventana:
    """The leaf window if it can be drawn here, or a ``NullVentana``.

    The leaf only manages the real standard output: with any other ``print_fn`` (tests, pipes)
    there is no leaf and ``print_fn`` is used as is.
    """
    if print_fn is not print:
        return NullVentana(print_fn)
    stream = stream or sys.stdout
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
    if (
        sin_logo
        or not hoja
        or platform == "win32"
        or env.get("COLORTERM", "").lower() not in ("truecolor", "24bit")
        or encoding != "utf8"
        or not stream.isatty()
    ):
        return NullVentana()
    leaf = hoja_svg.load()
    if leaf is None:
        return NullVentana()
    if size is None:

        def size() -> os.terminal_size:
            return os.get_terminal_size(stream.fileno())

    v = Ventana(leaf, stream, size, animacion)
    if start_thread:
        v.start()
    return v


class Ventana:
    def __init__(
        self,
        leaf: hoja_svg.Leaf,
        stream: TextIO,
        size: Callable[[], os.terminal_size],
        animacion: bool,
    ) -> None:
        self._leaf, self._stream, self._size, self._animated = leaf, stream, size, animacion
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._leaves: dict[int, Hoja] = {}
        self._state, self._quiet = "reposo", False
        self.level, self._shown = 0.0, 0.0
        self._speech: tuple[float, list[float], float] = (0.0, [], 1.0)
        self._lines, self._cols = 0, 0
        self._drawn: tuple[str, int] | None = None
        self._sent: list[str] = []  # rows on screen now
        self._off = False
        self.rows = 0
        self._opening = True
        self._guard(self._check_size)

    # -- what the loops call -------------------------------------------------------------------
    def estado(self, name: str, quieto: bool = False) -> None:
        self._state, self._quiet = name, quieto
        self._wake.set()

    def nivel(self, value: float) -> None:
        self.level = min(1.0, max(0.0, float(value)))

    def voz(self, levels: list[float], step: float) -> None:
        """RMS of each ``step`` seconds of the answer about to be spoken, from now."""
        self._speech = (time.monotonic(), [rms_to_level(x) for x in levels], step)

    def speech_level(self) -> float:
        start, levels, step = self._speech
        i = int((time.monotonic() - start) / step)
        return levels[i] if 0 <= i < len(levels) else 0.0

    def print(self, *values: object, sep: str = " ", end: str = "\n", **_: Any) -> None:
        with self._lock:
            self._stream.write(sep.join(str(v) for v in values) + end)
            self._stream.flush()

    def interval(self) -> float:
        if not self._animated or self._quiet:
            return QUIET_INTERVAL
        return 1 / REST_FPS if self._state == "reposo" else 1 / ACTIVE_FPS

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="savia-hoja", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        with self._lock:
            if self.rows and not self._off:
                with contextlib.suppress(OSError, ValueError):  # the terminal is gone
                    self._write(f"\x1b[r\x1b[{self._lines};1H{RESET}")
            self.rows = 0
            self._off = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- drawing -------------------------------------------------------------------------------
    def tick(self, t: float) -> None:
        """Draw one frame for time ``t`` if anything needs drawing."""
        self._guard(self._tick, t)

    def _run(self) -> None:
        t0 = time.monotonic()
        while not self._stop.is_set():
            self.tick(time.monotonic() - t0)
            self._wake.wait(self.interval())
            self._wake.clear()

    def _guard(self, fn: Callable[..., None], *args: object) -> None:
        with self._lock:
            if self._off:
                return
            try:
                fn(*args)
            except Exception:  # noqa: BLE001 - drawing must never take the assistant down
                self._turn_off()

    def _tick(self, t: float) -> None:
        self._check_size()
        if not self.rows:
            return
        leaf = self._hoja(self.rows)
        state = self._state
        if not self._animated or self._quiet:
            key = (state, self.rows)
            if self._drawn == key:
                return
            lines = leaf.still(state)
            self._drawn = key
        else:
            target = self.speech_level() if state == "hablando" else self.level
            self._shown += (target - self._shown) * _SMOOTH
            lines = leaf.frame(state, t, self._shown)
            self._drawn = None
        # Only the rows that changed since the last frame: the terminal redraws less.
        pad = " " * ((self._cols - leaf.width) // 2)
        sent = self._sent
        rows = "".join(
            f"\x1b[{i};1H{pad}{line}\x1b[K"
            for i, line in enumerate(lines, 1)
            if i > len(sent) or sent[i - 1] != line
        )
        if rows:
            self._write(SAVE + rows + RESTORE)
        self._sent = lines

    def _check_size(self) -> None:
        try:
            size = self._size()
            lines, cols = size.lines, size.columns
        except (OSError, ValueError):
            lines, cols = 0, 0
        if (lines, cols) == (self._lines, self._cols):
            return
        old = self.rows
        self._lines, self._cols = lines, cols
        rows = rows_for(lines)
        if rows and cols < self._hoja(rows).width:
            rows = 0
        self.rows, self._drawn, self._sent = rows, None, []
        opening, self._opening = self._opening, False
        if rows and opening:
            # Before anything is said: push the screen into the scrollback, start at the bottom.
            self._write(
                f"\x1b[r\x1b[{lines};1H"
                + "\n" * (rows + 1)
                + f"\x1b[{rows + 2};{lines}r\x1b[{lines};1H"
            )
        elif rows and old:
            # Still shown at the new size: redraw the leaf's area, the conversation stays.
            clear = "".join(f"\x1b[{i};1H\x1b[2K" for i in range(1, rows + 2))
            self._write(f"{SAVE}\x1b[r{clear}\x1b[{rows + 2};{lines}r{RESTORE}")
        elif rows:
            # Shown again: only what sits where the leaf goes scrolls into the scrollback.
            top = rows + 1
            self._write(
                f"{SAVE}\x1b[1;{top}r\x1b[{top};1H"
                + "\n" * top
                + f"\x1b[r\x1b[{top + 1};{lines}r{RESTORE}"
            )
        elif old:
            # Hidden: give the whole height back to the conversation, erasing nothing.
            self._write(f"{SAVE}\x1b[r{RESTORE}")

    def _hoja(self, rows: int) -> Hoja:
        if rows not in self._leaves:
            self._leaves[rows] = Hoja(self._leaf, rows)
        return self._leaves[rows]

    def _turn_off(self) -> None:
        self._off = True
        if self.rows:
            with contextlib.suppress(OSError, ValueError):  # the terminal already failed
                self._write(f"\x1b[r\x1b[{self._lines};1H{RESET}")
        self.rows = 0

    def _write(self, text: str) -> None:
        self._stream.write(text)
        self._stream.flush()
