# SPDX-License-Identifier: GPL-3.0-or-later
"""Weather from Open-Meteo. Fixed providers only; the model supplies just a place name."""

from __future__ import annotations

from typing import Any

import httpx

from asistente.tools import Tool

_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_MAX_PLACE = 100
_TIMEOUT = 15
_ERROR = "No puedo consultar el tiempo ahora."

_SKY = {
    0: "despejado",
    1: "casi despejado",
    2: "parcialmente nublado",
    3: "nublado",
    45: "niebla",
    48: "niebla",
    51: "llovizna",
    53: "llovizna",
    55: "llovizna fuerte",
    61: "lluvia débil",
    63: "lluvia",
    65: "lluvia fuerte",
    71: "nieve débil",
    73: "nieve",
    75: "nieve fuerte",
    80: "chubascos",
    81: "chubascos",
    82: "chubascos fuertes",
    95: "tormenta",
    96: "tormenta con granizo",
    99: "tormenta con granizo",
}


def _first(values: Any) -> Any:
    return values[0] if isinstance(values, list) and values else None


def _forecast(client: httpx.Client, place: str) -> str:
    geo = client.get(
        _GEO_URL, params={"name": place, "count": 1, "language": "es"}, timeout=_TIMEOUT
    ).json()
    results = geo.get("results")
    if not results:
        return "No encuentro ese lugar."
    found = results[0]
    wx = client.get(
        _FORECAST_URL,
        params={
            "latitude": found["latitude"],
            "longitude": found["longitude"],
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": 1,
        },
        timeout=_TIMEOUT,
    ).json()
    cur, day = wx["current"], wx["daily"]
    name = ", ".join(p for p in (found.get("name"), found.get("country")) if p)
    sky = _SKY.get(cur.get("weather_code"), "tiempo variable")
    return (
        f"En {name}: ahora {cur['temperature_2m']:.0f} °C "
        f"(sensación {cur['apparent_temperature']:.0f} °C), {sky}. "
        f"Hoy máxima {_first(day['temperature_2m_max']):.0f} °C, "
        f"mínima {_first(day['temperature_2m_min']):.0f} °C, "
        f"probabilidad de lluvia {_first(day['precipitation_probability_max'])} %."
    )


def make_tool(client: httpx.Client | None = None) -> Tool:
    def run(args: dict[str, Any]) -> str:
        place = str(args.get("lugar") or "").strip()[:_MAX_PLACE]
        if not place:
            return "Dime de qué lugar quieres el tiempo."
        try:
            if client is not None:
                return _forecast(client, place)
            with httpx.Client() as own:
                return _forecast(own, place)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return _ERROR

    return Tool(
        name="tiempo",
        description="Tiempo actual y previsión de hoy para un lugar.",
        parameters={
            "type": "object",
            "properties": {"lugar": {"type": "string", "description": "Ciudad o lugar"}},
            "required": ["lugar"],
        },
        run=run,
    )
