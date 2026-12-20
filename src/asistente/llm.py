# SPDX-License-Identifier: GPL-3.0-or-later
"""Direct chat client (OpenAI-compatible API: Ollama or OpenRouter) over httpx.

Everything sent out passes through ``redact`` first, including the API key's own value.
"""

from __future__ import annotations

import copy
from typing import Any

import httpx

from asistente.redact import redact

_TIMEOUT = 60


class LLMError(Exception):
    """The model could not be reached or answered something unusable."""


class ChatClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._api_key = api_key
        self._client = client

    def _redacted(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        extra = [self._api_key] if self._api_key else []
        out = copy.deepcopy(messages)
        for msg in out:
            if isinstance(msg.get("content"), str):
                msg["content"] = redact(msg["content"], extra)
            for call in msg.get("tool_calls") or []:
                fn = call.get("function") or {}
                if isinstance(fn.get("arguments"), str):
                    fn["arguments"] = redact(fn["arguments"], extra)
        return out

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        body: dict[str, Any] = {"model": self._model, "messages": self._redacted(messages)}
        if tools:
            body["tools"] = tools
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            if self._client is not None:
                resp = self._client.post(self._url, json=body, headers=headers, timeout=_TIMEOUT)
            else:
                with httpx.Client() as own:
                    resp = own.post(self._url, json=body, headers=headers, timeout=_TIMEOUT)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]
        except httpx.HTTPStatusError as exc:
            raise LLMError(
                f"El modelo respondió con error HTTP {exc.response.status_code}"
            ) from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"No puedo hablar con el modelo ({type(exc).__name__})") from None
