# SPDX-License-Identifier: GPL-3.0-or-later
"""Text to speech with Piper (local). The text is cleaned and capped before synthesis."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np

_LIMIT = 1500
_DEFAULT_RATE = 22050
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MARKUP = re.compile(r"[*_`#~>]")
_DEGREES = re.compile(r"(-)?(\d+(?:[.,]\d+)?)\s*°\s*C\b")
_PERCENT = re.compile(r"\s*%")
_KMH = re.compile(r"\bkm/h\b")


class TTSError(Exception):
    """The voice could not be produced; the message is meant for the user."""


def _speakable(text: str) -> str:
    """Piper spells symbols out letter by letter; write units as words instead."""
    text = _DEGREES.sub(lambda m: f"{'menos ' if m[1] else ''}{m[2]} grados", text)
    text = _PERCENT.sub(" por ciento", text)
    return _KMH.sub("kilómetros por hora", text)


def prepare_text(text: str, limit: int = _LIMIT) -> str:
    text = _LINK.sub(r"\1", text)
    text = _speakable(text)
    text = _MARKUP.sub("", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


class _PiperEngine:
    def __init__(self, model_path: Path) -> None:
        self._model_path = model_path
        self._voice: Any = None

    def synth(self, text: str) -> tuple[np.ndarray, int]:
        if self._voice is None:
            from piper_tts import PiperVoice

            self._voice = PiperVoice.load(self._model_path)
        chunks = list(self._voice.synthesize(text))
        if not chunks:
            return np.zeros(0, dtype=np.float32), _DEFAULT_RATE
        audio = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32)
        return audio, int(chunks[0].sample_rate)


class Voice:
    def __init__(self, model_path: str | Path, engine: Any = None) -> None:
        self._engine = engine or _PiperEngine(Path(model_path))

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Return (mono float32 audio, sample rate). Empty text gives empty audio."""
        clean = prepare_text(text)
        if not clean:
            return np.zeros(0, dtype=np.float32), _DEFAULT_RATE
        try:
            audio, rate = self._engine.synth(clean)
        except Exception:  # noqa: BLE001 - any engine failure becomes a user-facing error
            raise TTSError("No he podido generar la voz.") from None
        return np.asarray(audio, dtype=np.float32).reshape(-1), int(rate)
