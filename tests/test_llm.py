# SPDX-License-Identifier: GPL-3.0-or-later
import json

import httpx
import pytest

from asistente.llm import ChatClient, LLMError

REPLY = {"choices": [{"message": {"role": "assistant", "content": "hola"}}]}
KEY = "sk-or-v1-abcdefghijklmnopqrstuvwx"


def _client(handler, **kw):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return ChatClient("http://llm.test/v1", "modelo", client=http, **kw)


def _capture():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=REPLY)

    return seen, handler


def test_chat_returns_message():
    seen, handler = _capture()
    msg = _client(handler).chat([{"role": "user", "content": "hola"}], [])
    assert msg["content"] == "hola"
    assert str(seen[0].url) == "http://llm.test/v1/chat/completions"
    body = json.loads(seen[0].content)
    assert body["model"] == "modelo"
    assert "tools" not in body


def test_chat_redacts_every_outgoing_string():
    seen, handler = _capture()
    messages = [
        {"role": "system", "content": "contraseña: hunter2"},
        {"role": "user", "content": f"mi clave es {KEY}"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "1",
                    "type": "function",
                    "function": {"name": "t", "arguments": json.dumps({"x": KEY})},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "1", "content": f"resultado {KEY}"},
    ]
    _client(handler).chat(messages, [{"type": "function"}])
    sent = seen[0].content.decode()
    assert "sk-or-v1" not in sent
    assert "hunter2" not in sent
    assert "[oculto]" in sent
    # the caller's own messages are not modified
    assert KEY in messages[1]["content"]


def test_chat_redacts_api_key_value():
    seen, handler = _capture()
    key = "clave-de-prueba-123456"
    _client(handler, api_key=key).chat([{"role": "user", "content": f"toma {key}"}], [])
    assert key not in seen[0].content.decode()


def test_chat_sends_bearer_only_when_key():
    seen, handler = _capture()
    _client(handler).chat([{"role": "user", "content": "x"}], [])
    assert "authorization" not in seen[0].headers
    _client(handler, api_key="clave-de-prueba-123456").chat([{"role": "user", "content": "x"}], [])
    assert seen[1].headers["authorization"] == "Bearer clave-de-prueba-123456"


def test_chat_wraps_http_errors_without_leaking_key():
    key = "clave-de-prueba-123456"

    def server_error(request):
        return httpx.Response(500, text=f"error {key}")

    def timeout(request):
        raise httpx.ReadTimeout("lento")

    def not_json(request):
        return httpx.Response(200, content=b"no json")

    for handler in (server_error, timeout, not_json):
        with pytest.raises(LLMError) as exc:
            _client(handler, api_key=key).chat([{"role": "user", "content": "x"}], [])
        assert key not in str(exc.value)
