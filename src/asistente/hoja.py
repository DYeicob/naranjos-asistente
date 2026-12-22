# SPDX-License-Identifier: GPL-3.0-or-later
"""Savia's leaf in braille with 24-bit colour, animated by state.

A port of Yeicob's demo (``savia-braille-demo.py``): same look and states, but the geometry comes
from ``savia-hoja.svg`` (see ``hoja_svg``) instead of numbers written by hand. Pure functions of
(state, time, level): the terminal side lives in ``ventana``.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from asistente.hoja_svg import Leaf, Point

STATES = ("reposo", "escuchando", "pensando", "hablando")

_COLOURS = {
    "out": (0x7A, 0x33, 0x00),  # brighter than the SVG: must read on #121212
    "base": (0xA0, 0x44, 0x00),
    "dim": (0xD0, 0x58, 0x00),  # breathing: between base and sap
    "sap": (0xFF, 0x6B, 0x00),
    "flash": (0xFF, 0xB3, 0x47),
    "stem": (0x5B, 0xBF, 0x4A),
}
_PRIORITY = {"out": 0, "base": 1, "stem": 1, "dim": 2, "sap": 3, "flash": 4}
_ESC = {k: f"\x1b[38;2;{r};{g};{b}m" for k, (r, g, b) in _COLOURS.items()}
_BIT = {(0, 0): 1, (0, 1): 2, (0, 2): 4, (1, 0): 8, (1, 1): 16, (1, 2): 32, (0, 3): 64, (1, 3): 128}
_SPEED = 300.0  # pulse speed, SVG units per second
_PULSE_LIFE = 2.4
_STILL_T, _STILL_LEVEL = 1.2, 0.7


def thinking_order(n: int) -> list[int]:
    """Veins the thinking pulse visits, in turn."""
    return [(k * 3) % 10 for k in range(n)]


@dataclass
class _Path:
    kind: str  # "mid" or "vein"
    idx: int  # vein number, -1 for the midrib
    h: float  # distance along the midrib where the path starts
    samples: list[tuple[tuple[int, int], float]]
    length: float
    node: tuple[int, int]
    segs: list[tuple[float, float, str]] = field(default_factory=list)
    flash: float = 0.0


@dataclass
class _Pulse:
    t0: float
    amp: float
    target: object  # "mid", a vein number, or None for every vein


class Hoja:
    def __init__(self, leaf: Leaf, rows: int) -> None:
        xs = [p[0] for curve in leaf.outline for p in curve]
        ys = [p[1] for curve in leaf.outline for p in curve] + [p[1] for p in leaf.stem]
        self._x0, self._y0 = min(xs), min(ys)
        self.rows = rows
        self._scale = rows * 4 / (max(ys) - self._y0)
        self.width = math.ceil((max(xs) - self._x0) * self._scale / 2)
        self._w, self._h = self.width * 2, rows * 4

        base = leaf.midrib[0]
        mid_samples, mid_len = self._polyline(leaf.midrib)
        self._paths = [
            _Path("mid", -1, 0.0, mid_samples, mid_len, self._dot(*leaf.top_node)),
        ]
        for i, vein in enumerate(leaf.veins):
            samples, length = self._polyline(vein)
            start = math.hypot(vein[0][0] - base[0], vein[0][1] - base[1])
            self._paths.append(_Path("vein", i, start, samples, length, self._dot(*leaf.nodes[i])))
        self._outline = [self._dot(*p) for curve in leaf.outline for p in _bezier(curve)]
        self._stem = [d for d, _ in self._polyline(leaf.stem)[0]]
        self._static = self._static_layer()
        self._state = ""
        self._pulses: list[_Pulse] = []
        self._next = 0.0
        self._tick = 0

    # -- geometry ------------------------------------------------------------------------------
    def _dot(self, x: float, y: float) -> tuple[int, int]:
        return round((x - self._x0) * self._scale), round((y - self._y0) * self._scale)

    def _polyline(self, pts: list[Point]) -> tuple[list[tuple[tuple[int, int], float]], float]:
        out, s = [], 0.0
        for (x0, y0), (x1, y1) in itertools.pairwise(pts):
            seg = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(seg * self._scale * 2))
            for i in range(n):
                t = i / n
                out.append((self._dot(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t), s + seg * t))
            s += seg
        out.append((self._dot(*pts[-1]), s))
        return out, s

    # -- animation -----------------------------------------------------------------------------
    def frame(self, state: str, t: float, level: float) -> list[str]:
        """One frame of the animation at time ``t`` (seconds) with a 0..1 sound level."""
        state = state if state in STATES else "reposo"
        if state != self._state:
            self._state, self._pulses, self._tick, self._next = state, [], 0, t
        self._step(t, level)
        return self._draw(t, level)

    def still(self, state: str) -> list[str]:
        """A fixed image of a state (for ``[ventana] animacion = false``)."""
        state = state if state in STATES else "reposo"
        self._state = state
        self._pulses = {
            "reposo": [_Pulse(0.9, 0.35, "mid")],
            "pensando": [_Pulse(0.9, 0.7, 4)],
            "hablando": [_Pulse(0.3, 0.8, None), _Pulse(0.9, 0.6, None)],
        }.get(state, [])
        return self._draw(_STILL_T, _STILL_LEVEL)

    def _step(self, t: float, a: float) -> None:
        s = self._state
        if s == "reposo" and t >= self._next:
            self._pulses.append(_Pulse(t, 0.35, "mid"))
            self._next = t + 3.2
        if s == "hablando" and t >= self._next and a > 0.1:
            self._pulses.append(_Pulse(t, a, None))
            self._next = t + 0.6 - 0.45 * a
        if s == "pensando" and t >= self._next:
            self._pulses.append(_Pulse(t, 0.7, (self._tick * 3) % 10))
            self._tick += 1
            self._next = t + 0.8
        self._pulses = [p for p in self._pulses if t - p.t0 < _PULSE_LIFE]

    def _segments(self, t: float, a: float) -> None:
        for p in self._paths:
            p.segs, p.flash = [], 0.0
        mid = self._paths[0]

        def add(p: _Path, start: float, end: float, colour: str) -> None:
            p.segs.append((max(0.0, start), min(p.length, end), colour))

        if self._state == "escuchando":
            add(mid, mid.length * (1 - (0.2 + 0.6 * a)), mid.length, "sap")
            for p in self._paths[1:]:
                f = min(1.0, 0.06 + a * (0.45 + 0.55 * abs(math.sin(t * 3.1 + p.idx * 1.7))))
                add(p, p.length * (1 - f), p.length, "flash")
                p.flash = f * 0.9
            return
        if self._state == "reposo" and math.sin(t * 1.6) > 0:
            add(mid, 0, mid.length, "dim")
        heights = {p.idx: p.h for p in self._paths[1:]}
        for pulse in self._pulses:
            head, d = (t - pulse.t0) * _SPEED, 30 + 60 * pulse.amp
            colour = "flash" if pulse.amp > 0.6 else "sap"
            target = pulse.target
            limit = heights.get(target) if isinstance(target, int) else None
            for p in self._paths:
                if p.kind == "mid":
                    add(p, head - d, head if limit is None else min(head, limit), colour)
                    if target is None or target == "mid":
                        self._flash(p, pulse.amp, (head - p.length) / _SPEED)
                elif target is None or target == p.idx:
                    vh = head - p.h
                    add(p, vh - d, vh, colour)
                    self._flash(p, pulse.amp, (vh - p.length) / _SPEED)

    @staticmethod
    def _flash(p: _Path, amp: float, dt: float) -> None:
        if dt > 0:
            p.flash = max(p.flash, amp * math.exp(-dt * 3))

    def _draw(self, t: float, a: float) -> list[str]:
        self._segments(t, a)
        dots = dict(self._static)
        for p in self._paths:
            if p.segs:
                for d, s in p.samples:
                    colour = "base"
                    for start, end, c in p.segs:
                        if start <= s <= end and _PRIORITY[c] >= _PRIORITY[colour]:
                            colour = c
                    if colour != "base":
                        self._put(dots, d, colour)
        for p in self._paths:
            if p.flash > 0.12:
                self._node(dots, p.node, 2.2 if p.flash > 0.6 else 1.5, "flash")
        return self._cells(dots)

    def _put(self, dots: dict[tuple[int, int], str], d: tuple[int, int], colour: str) -> None:
        x, y = d
        if 0 <= x < self._w and 0 <= y < self._h:
            old = dots.get(d)
            if old is None or _PRIORITY[colour] >= _PRIORITY[old]:
                dots[d] = colour

    def _node(self, dots: dict, node: tuple[int, int], r: float, colour: str) -> None:
        nx, ny = node
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                if dx * dx + dy * dy <= r * r:
                    self._put(dots, (nx + dx, ny + dy), colour)

    def _static_layer(self) -> dict[tuple[int, int], str]:
        """What every frame has: outline, stem, unlit paths and nodes."""
        dots: dict[tuple[int, int], str] = {}
        for d in self._outline:
            self._put(dots, d, "out")
        for d in self._stem:
            self._put(dots, d, "stem")
        for p in self._paths:
            for d, _ in p.samples:
                self._put(dots, d, "base")
        for p in self._paths:
            self._node(dots, p.node, 1.0, "base")
        return dots

    def _cells(self, dots: dict[tuple[int, int], str]) -> list[str]:
        # Only the lit dots are visited: far fewer than the 8 positions of every cell.
        bits: dict[tuple[int, int], int] = {}
        best: dict[tuple[int, int], str] = {}
        for (x, y), colour in dots.items():
            cell = (y >> 2, x >> 1)
            bits[cell] = bits.get(cell, 0) | _BIT[(x & 1, y & 3)]
            old = best.get(cell)
            if old is None or _PRIORITY[colour] > _PRIORITY[old]:
                best[cell] = colour
        lines = []
        for row in range(self.rows):
            out: list[str] = []
            last = None
            for col in range(self.width):
                b = bits.get((row, col))
                if not b:
                    out.append(" ")
                    continue
                colour = best[(row, col)]
                if colour != last:
                    out.append(_ESC[colour])
                    last = colour
                out.append(chr(0x2800 + b))
            lines.append("".join(out) + "\x1b[0m")
        return lines


def _bezier(curve: tuple[Point, Point, Point, Point], n: int = 160) -> list[Point]:
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = curve
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append(
            (
                u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3,
            )
        )
    return pts
