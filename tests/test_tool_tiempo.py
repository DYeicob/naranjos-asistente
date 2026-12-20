# SPDX-License-Identifier: GPL-3.0-or-later
import httpx

from asistente.tools import tiempo

GEO = {
    "results": [
        {"name": "Madrid", "latitude": 40.4, "longitude": -3.7, "country": "España"},
    ]
}
FORECAST = {
    "current": {"temperature_2m": 18.2, "apparent_temperature": 17.0, "weather_code": 2},
    "daily": {
        "temperature_2m_max": [21.0, 22.0],
        "temperature_2m_min": [9.0, 10.0],
        "precipitation_probability_max": [10, 40],
    },
}


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok_handler(seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.host == "geocoding-api.open-meteo.com":
            return httpx.Response(200, json=GEO)
        return httpx.Response(200, json=FORECAST)

    return handler


def test_tiempo_formats_forecast():
    tool = tiempo.make_tool(_client(_ok_handler()))
    text = tool.run({"lugar": "Madrid"})
    for fragment in ("Madrid", "18", "21", "9", "10 %"):
        assert fragment in text


def test_tiempo_unknown_place():
    def handler(request):
        return httpx.Response(200, json={})

    tool = tiempo.make_tool(_client(handler))
    assert tool.run({"lugar": "Zzzzzz"}) == "No encuentro ese lugar."


def test_tiempo_network_error():
    def handler(request):
        raise httpx.ConnectError("sin red")

    tool = tiempo.make_tool(_client(handler))
    assert tool.run({"lugar": "Madrid"}) == "No puedo consultar el tiempo ahora."


def test_tiempo_timeout():
    def handler(request):
        raise httpx.ReadTimeout("lento")

    tool = tiempo.make_tool(_client(handler))
    assert tool.run({"lugar": "Madrid"}) == "No puedo consultar el tiempo ahora."


def test_tiempo_malformed_json():
    def handler(request):
        return httpx.Response(200, content=b"no es json")

    tool = tiempo.make_tool(_client(handler))
    assert tool.run({"lugar": "Madrid"}) == "No puedo consultar el tiempo ahora."


def test_tiempo_limits_place_length():
    seen = []
    tool = tiempo.make_tool(_client(_ok_handler(seen)))
    tool.run({"lugar": "a" * 500})
    assert len(seen[0].url.params["name"]) == 100


def test_tiempo_empty_place_makes_no_request():
    seen = []
    tool = tiempo.make_tool(_client(_ok_handler(seen)))
    assert tool.run({"lugar": "   "}) == "Dime de qué lugar quieres el tiempo."
    assert tool.run({}) == "Dime de qué lugar quieres el tiempo."
    assert seen == []
