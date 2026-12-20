# SPDX-License-Identifier: GPL-3.0-or-later
"""Real-model smoke test: runs only when ASISTENTE_SMOKE_MODELS points to a models folder."""

import os
from pathlib import Path

import pytest

from asistente import models
from asistente.tts import Voice

MODELS = os.environ.get("ASISTENTE_SMOKE_MODELS")
VOICE_FILE = models.VOICES[models.DEFAULT_VOICE].url_model.rsplit("/", 1)[-1]


@pytest.mark.slow
@pytest.mark.skipif(
    not MODELS or not (Path(MODELS or "") / VOICE_FILE).exists(),
    reason="Piper voice not downloaded",
)
def test_real_voice_produces_audio():
    audio, rate = Voice(Path(MODELS) / VOICE_FILE).synthesize("Hola, ¿qué tal?")
    assert rate > 8000
    assert len(audio) > rate // 4
