# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from asistente.tts import TTSError, Voice, prepare_text


def test_prepare_text_strips_markdown():
    raw = "# Título\n**Hola** _mundo_ `code` y [un enlace](https://example.com/x)"
    out = prepare_text(raw)
    for mark in ("#", "*", "_", "`", "](", "https://"):
        assert mark not in out
    assert "Hola" in out
    assert "un enlace" in out


def test_prepare_text_truncates_to_limit():
    assert len(prepare_text("a" * 5000)) == 1500
    assert len(prepare_text("a" * 50, limit=10)) == 10


def test_prepare_text_collapses_whitespace():
    assert prepare_text("hola   \n\n  mundo\t!") == "hola mundo !"


class FakeEngine:
    def __init__(self, error=None):
        self.texts = []
        self._error = error

    def synth(self, text):
        self.texts.append(text)
        if self._error:
            raise self._error
        return np.ones(100, dtype=np.float32) * 0.1, 22050


def test_synthesize_uses_engine_with_prepared_text():
    engine = FakeEngine()
    audio, rate = Voice("ruta", engine=engine).synthesize("**Hola**   mundo")
    assert engine.texts == ["Hola mundo"]
    assert rate == 22050
    assert audio.dtype == np.float32
    assert audio.ndim == 1


def test_empty_text_returns_empty_audio_without_engine_call():
    engine = FakeEngine()
    audio, rate = Voice("ruta", engine=engine).synthesize("  ** `` ")
    assert len(audio) == 0
    assert rate > 0
    assert engine.texts == []


def test_synthesize_wraps_engine_errors():
    with pytest.raises(TTSError) as exc:
        Voice("ruta", engine=FakeEngine(error=RuntimeError("boom"))).synthesize("hola")
    assert "voz" in str(exc.value)
    assert "boom" not in str(exc.value)


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("ahora 10 °C", "ahora 10 grados"),
        ("mínima de -3 °C", "mínima de menos 3 grados"),
        ("sensación 9.5 °C.", "sensación 9.5 grados."),
        ("hace 20°C", "hace 20 grados"),
        ("95 % de lluvia", "95 por ciento de lluvia"),
        ("lluvia 95%", "lluvia 95 por ciento"),
        ("viento 12 km/h", "viento 12 kilómetros por hora"),
    ],
)
def test_prepare_text_spells_units_as_words(written, spoken):
    assert prepare_text(written) == spoken
