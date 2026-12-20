# SPDX-License-Identifier: GPL-3.0-or-later
"""Current local time and date, in Spanish. No network."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from asistente.tools import Tool

_DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def run(args: dict[str, Any], now: Callable[[], datetime] = datetime.now) -> str:
    t = now()
    return (
        f"Son las {t:%H:%M} del {_DAYS[t.weekday()]} {t.day} de {_MONTHS[t.month - 1]} de {t.year}."
    )


TOOL = Tool(
    name="hora",
    description="Dice la hora y la fecha actuales del equipo.",
    parameters={"type": "object", "properties": {}},
    run=run,
)
