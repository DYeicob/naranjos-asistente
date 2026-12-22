# SPDX-License-Identifier: GPL-3.0-or-later
"""Speech to text with faster-whisper (local). Audio never leaves the PC."""

from __future__ import annotations

import os
import re
import traceback
import unicodedata
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from asistente.paths import data_dir
from asistente.redact import redact

# Local log of transcription failures (the loops only say "could not transcribe").
FAILURE_LOG = "errores.log"
MAX_LOG_BYTES = 1_000_000  # past this the log starts over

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
    "Oye Savia. Qué hora es. Qué tiempo hace en Madrid. Abre example punto org. Sí. No."
)

# Hint for the English pass that only looks for an English wake phrase.
_ENGLISH_PROMPT = "Hey Savia. Wake up, Savia. Hey Naranjos."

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

    def transcribe(self, audio: np.ndarray, language: str = "es") -> str:
        segments, _info = self._load().transcribe(
            audio,
            language=language,
            vad_filter=True,
            beam_size=5,
            initial_prompt=self._prompt if language == "es" else _ENGLISH_PROMPT,
        )
        kept = (
            seg.text.strip()
            for seg in segments
            if getattr(seg, "no_speech_prob", 0.0) <= _MAX_NO_SPEECH_PROB
        )
        return clean_transcript(" ".join(kept), self._prompt)


def log_failure(where: str) -> Path | None:
    """Append the exception being handled, redacted, to the error log. None if it can't."""
    path = data_dir() / FAILURE_LOG
    entry = f"{datetime.now().isoformat(timespec='seconds')} {where}\n{traceback.format_exc()}\n"
    try:
        too_big = path.is_file() and path.stat().st_size > MAX_LOG_BYTES
        fd = os.open(
            path, os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if too_big else os.O_APPEND), 0o600
        )
        with os.fdopen(fd, "w", encoding="utf-8") as log:
            log.write(redact(entry))
    except OSError:
        return None
    return path


def failure_message(where: str) -> str:
    """What the loops print when Whisper fails: the error goes to the log, its path to the user."""
    path = log_failure(where)
    if path is None:
        return "No he podido transcribir el audio."
    return f"No he podido transcribir el audio (detalles en {path})."
