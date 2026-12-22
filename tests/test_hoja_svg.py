# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry of Savia's leaf, read from the SVG shipped as package data."""

from importlib import resources

import pytest

from asistente import hoja_svg

GOOD = resources.files("asistente").joinpath("savia-hoja.svg").read_text(encoding="utf-8")


def test_packaged_leaf_has_no_metadata():
    assert "<metadata" not in GOOD and "c2pa" not in GOOD.lower()


def test_reads_the_geometry_from_the_packaged_svg():
    leaf = hoja_svg.load()
    assert leaf is not None
    assert len(leaf.veins) == 10 and len(leaf.nodes) == 10
    assert leaf.veins[2][0] == (200, 262) and leaf.veins[2][-1] == (115, 188.2)
    assert leaf.midrib == [(200, 350), (200, 62)]
    assert leaf.stem == [(200, 392), (200, 350)]
    assert leaf.nodes[2] == (115, 188.2) and leaf.top_node == (200, 56)
    assert len(leaf.outline) == 2 and leaf.outline[0][0] == (200, 350)  # two cubic curves
    assert leaf.view == (0, 0, 400, 420)


def test_unknown_elements_and_attributes_are_ignored():
    extra = GOOD.replace(
        "<title>Savia</title>",
        '<title>Savia</title><desc>x</desc><metadata><foo bar="1"/></metadata>',
    )
    assert hoja_svg.parse(extra) == hoja_svg.parse(GOOD)


@pytest.mark.parametrize(
    "broken",
    [
        GOOD.replace('id="vena-3"', 'id="otra"'),
        GOOD.replace('id="nodo-9"', 'id="otro"'),
        GOOD.replace('id="contorno"', 'id="x"'),
        "<svg",
        "",
        GOOD.replace('d="M200 262 L166 228', 'd="M200 262 Q166 228'),
        GOOD.replace('d="M200 392 L200 350"', 'd="M200 392 L200"'),  # truncated path
    ],
)
def test_a_broken_or_incomplete_svg_gives_none(broken):
    assert hoja_svg.parse(broken) is None
