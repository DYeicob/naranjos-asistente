# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime

import pytest

from asistente.tools import Registry, Tool, hora


def _tool(name="eco"):
    return Tool(
        name=name,
        description="Repite el texto",
        parameters={"type": "object", "properties": {}},
        run=lambda args: "ok",
    )


def test_registry_get_and_schemas():
    reg = Registry()
    reg.register(_tool("eco"))
    assert reg.get("eco").name == "eco"
    assert reg.get("nada") is None
    assert reg.schemas() == [
        {
            "type": "function",
            "function": {
                "name": "eco",
                "description": "Repite el texto",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]


def test_register_duplicate_raises():
    reg = Registry()
    reg.register(_tool("eco"))
    with pytest.raises(ValueError):
        reg.register(_tool("eco"))


def test_hora_returns_spanish_sentence():
    text = hora.run({}, now=lambda: datetime(2026, 12, 15, 14, 5))
    assert "14:05" in text
    assert "15 de diciembre de 2026" in text
    assert "martes" in text


def test_hora_tool_is_registered_shape():
    assert hora.TOOL.name == "hora"
    assert hora.TOOL.run({}).startswith("Son las")
