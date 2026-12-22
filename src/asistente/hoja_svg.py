# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry of Savia's leaf, read from ``savia-hoja.svg`` (package data), not copied by hand.

Only the elements the animation needs are read, by id: ``contorno`` (cubic curves), ``tallo``,
``nervio`` and ``vena-0…9`` (polylines), ``nodo-nervio`` and ``nodo-0…9`` (circles). Anything else
in the file (titles, groups, metadata…) is ignored. A missing id or an unexpected path gives None.
"""

from __future__ import annotations

import re

# Only our own package data file is parsed, never downloaded or user content.
import xml.etree.ElementTree as ET  # nosec B405
from dataclasses import dataclass
from importlib import resources

Point = tuple[float, float]
Cubic = tuple[Point, Point, Point, Point]

DATA_FILE = "savia-hoja.svg"
VEINS = 10
_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)")


@dataclass(frozen=True)
class Leaf:
    view: tuple[float, float, float, float]
    outline: list[Cubic]
    stem: list[Point]
    midrib: list[Point]
    veins: list[list[Point]]
    nodes: list[Point]
    top_node: Point


def load() -> Leaf | None:
    """The leaf shipped with the package, or None if it can't be read."""
    try:
        text = resources.files("asistente").joinpath(DATA_FILE).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    return parse(text)


def parse(text: str) -> Leaf | None:
    try:
        root = ET.fromstring(text)  # nosec B314
    except ET.ParseError:
        return None
    by_id = {el.get("id"): el for el in root.iter() if el.get("id")}
    try:
        view = tuple(float(v) for v in root.get("viewBox", "").split())
        if len(view) != 4:
            return None
        outline = _cubics(by_id["contorno"].get("d", ""))
        stem = _polyline(by_id["tallo"].get("d", ""))
        midrib = _polyline(by_id["nervio"].get("d", ""))
        veins = [_polyline(by_id[f"vena-{i}"].get("d", "")) for i in range(VEINS)]
        nodes = [_center(by_id[f"nodo-{i}"]) for i in range(VEINS)]
        top_node = _center(by_id["nodo-nervio"])
    except (KeyError, ValueError, IndexError):
        return None
    return Leaf(view, outline, stem, midrib, veins, nodes, top_node)  # type: ignore[arg-type]


def _center(el: ET.Element) -> Point:
    return float(el.get("cx", "")), float(el.get("cy", ""))


def _tokens(d: str) -> list[str]:
    return _TOKEN.findall(d)


def _polyline(d: str) -> list[Point]:
    """Points of an ``M x y L x y …`` path; anything else raises ValueError."""
    tokens = _tokens(d)
    points: list[Point] = []
    i = 0
    while i < len(tokens):
        cmd = tokens[i]
        if cmd not in ("M", "L") or (cmd == "M") != (i == 0):
            raise ValueError(d)
        points.append((float(tokens[i + 1]), float(tokens[i + 2])))
        i += 3
    if len(points) < 2:
        raise ValueError(d)
    return points


def _cubics(d: str) -> list[Cubic]:
    """Curves of an ``M x y C … C … Z`` path; anything else raises ValueError."""
    tokens = [t for t in _tokens(d) if t != "Z"]
    if len(tokens) < 3 or tokens[0] != "M":
        raise ValueError(d)
    start: Point = (float(tokens[1]), float(tokens[2]))
    curves: list[Cubic] = []
    i = 3
    while i < len(tokens):
        if tokens[i] != "C":
            raise ValueError(d)
        nums = [float(n) for n in tokens[i + 1 : i + 7]]
        if len(nums) != 6:
            raise ValueError(d)
        p1, p2, p3 = (nums[0], nums[1]), (nums[2], nums[3]), (nums[4], nums[5])
        curves.append((start, p1, p2, p3))
        start = p3
        i += 7
    if not curves:
        raise ValueError(d)
    return curves
