# SPDX-License-Identifier: GPL-3.0-or-later
"""Speech to text with faster-whisper (local). Audio never leaves the PC."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

# Whisper invents these on silence or noise. Matched against accent-free, lowercase text.
_PHANTOMS = [
    re.compile(r".*amara\.org.*"),
    re.compile(r"gracias por (ver|vernos|mirar)( este| el)?( video)?"),
    re.compile(r"suscribete( al canal)?"),
    re.compile(r"(muchas )?gracias"),
    re.compile(r"hasta la proxima"),
]

# Vocabulary hint for Whisper: biases it towards the words this assistant is asked.
INITIAL_PROMPT = (
    "Asistente de voz. Qué hora es. Qué tiempo hace en Madrid. Abre example punto org. Sí. No."
)

# Whisper's own estimate that a segment is not speech. Above this it is noise, not words.
_MAX_NO_SPEECH_PROB = 0.6


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", text).strip()


def clean_transcript(text: str, hint: str = INITIAL_PROMPT) -> str:
    """Trim the text; return "" for empty, punctuation-only or known phantom phrases."""
    text = text.strip()
    plain = _plain(text)
    if not plain:
        return ""
    if any(p.fullmatch(plain) for p in _PHANTOMS):
        return ""
    if plain == _plain(hint):  # Whisper sometimes echoes its hint on noise
        return ""
    return text


class Transcriber:
    def __init__(
        self, model_path: str | Path, model: Any = None, hint_words: Sequence[str] = ()
    ) -> None:
        self._model_path = str(model_path)
        self._model = model
        words = [w.strip() for w in hint_words if w.strip()]
        # Names of the user's sites go into the hint so Whisper spells them right.
        self._prompt = f"{INITIAL_PROMPT} {'. '.join(words)}." if words else INITIAL_PROMPT

    def _load(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(self._model_path, device="cpu", compute_type="int8")
        return self._model

    def transcribe(self, audio: np.ndarray) -> str:
        segments, _info = self._load().transcribe(
            audio,
            language="es",
            vad_filter=True,
            beam_size=5,
            initial_prompt=self._prompt,
        )
        kept = (
            seg.text.strip()
            for seg in segments
            if getattr(seg, "no_speech_prob", 0.0) <= _MAX_NO_SPEECH_PROB
        )
        return clean_transcript(" ".join(kept), self._prompt)
