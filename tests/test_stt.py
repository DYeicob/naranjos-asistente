# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from asistente.stt import FAILURE_LOG, MAX_LOG_BYTES, Transcriber, clean_transcript, log_failure


@pytest.mark.parametrize(
    "phantom",
    [
        "Subtítulos realizados por la comunidad de Amara.org",
        "subtítulos realizados por la comunidad de amara.org.",
        "¡Gracias por ver el vídeo!",
        "Gracias por ver.",
        "Suscríbete al canal",
        "Amara.org",
        "¡Gracias!",
        "Muchas gracias.",
        "Hasta la próxima.",
    ],
)
def test_clean_transcript_drops_phantoms(phantom):
    assert clean_transcript(phantom) == ""


@pytest.mark.parametrize("text", ["qué hora es", "sí", "  abre youtube  ", "gracias por la hora"])
def test_clean_transcript_keeps_normal_text(text):
    assert clean_transcript(text) == text.strip()


@pytest.mark.parametrize("text", ["", "...", " . ", "¿?", "   "])
def test_clean_transcript_drops_empty_and_punctuation(text):
    assert clean_transcript(text) == ""


class FakeModel:
    def __init__(self, texts):
        self._texts = texts
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        return iter(SimpleNamespace(text=t) for t in self._texts), SimpleNamespace()


def test_transcriber_joins_segments_and_passes_language_and_vad():
    model = FakeModel([" ¿Qué hora", " es?"])
    audio = np.zeros(1600, dtype=np.float32)
    text = Transcriber("ruta", model=model).transcribe(audio)
    assert text == "¿Qué hora es?"
    _, kwargs = model.calls[0]
    assert kwargs["language"] == "es"
    assert kwargs["vad_filter"] is True


def test_transcriber_returns_empty_for_phantom():
    model = FakeModel(["Subtítulos realizados por la comunidad de Amara.org"])
    assert Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32)) == ""


def test_transcriber_returns_empty_when_no_segments():
    assert Transcriber("ruta", model=FakeModel([])).transcribe(np.zeros(1600, np.float32)) == ""


class FakeModelWithProbs(FakeModel):
    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        segments = [SimpleNamespace(text=t, no_speech_prob=p) for t, p in self._texts]
        return iter(segments), SimpleNamespace()


@pytest.mark.parametrize(
    "segments, expected",
    [
        ([("Sí.", 0.9)], ""),
        ([("Sí.", 0.1)], "Sí."),
        ([("Abre", 0.1), ("el ruido", 0.8), ("la web", 0.2)], "Abre la web"),
        ([("Sí.", 0.6)], "Sí."),
    ],
)
def test_transcriber_drops_segments_that_are_probably_not_speech(segments, expected):
    model = FakeModelWithProbs(segments)
    assert Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32)) == expected


def test_transcriber_passes_vocabulary_hint_to_whisper():
    model = FakeModel([" ¿Qué hora es?"])
    Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32))
    _, kwargs = model.calls[0]
    hint = kwargs["initial_prompt"]
    assert isinstance(hint, str)
    for word in ("hora", "tiempo", "abre", "punto"):
        assert word in hint.lower()


def test_transcriber_drops_the_hint_if_whisper_echoes_it_back():
    from asistente.stt import INITIAL_PROMPT

    model = FakeModel([INITIAL_PROMPT])
    assert Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32)) == ""


def test_transcriber_adds_site_names_to_the_vocabulary_hint():
    from asistente.stt import INITIAL_PROMPT

    model = FakeModel([" Abre Campus."])
    Transcriber("ruta", model=model, hint_words=["Campus", "Correo Uni"]).transcribe(
        np.zeros(1600, np.float32)
    )
    hint = model.calls[0][1]["initial_prompt"]
    assert hint.startswith(INITIAL_PROMPT)
    assert "Campus" in hint and "Correo Uni" in hint


def test_transcriber_hint_is_unchanged_without_site_names():
    from asistente.stt import INITIAL_PROMPT

    model = FakeModel([" Hola."])
    Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32))
    assert model.calls[0][1]["initial_prompt"] == INITIAL_PROMPT


class EchoModel(FakeModel):
    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        return iter([SimpleNamespace(text=kwargs["initial_prompt"])]), SimpleNamespace()


def test_transcriber_drops_the_extended_hint_if_whisper_echoes_it_back():
    t = Transcriber("ruta", model=EchoModel([]), hint_words=["Campus"])
    assert t.transcribe(np.zeros(1600, np.float32)) == ""


def _fail(message):
    try:
        raise RuntimeError(message)
    except RuntimeError:
        return log_failure("transcribir")


def test_failure_log_keeps_the_error_redacted_and_private(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    path = _fail("modelo roto con la tarjeta 4111 1111 1111 1111")
    assert path == tmp_path / FAILURE_LOG
    text = path.read_text(encoding="utf-8")
    assert "transcribir" in text and "RuntimeError: modelo roto" in text
    assert "Traceback" in text  # the whole trace, not only the message
    assert "4111" not in text and "[oculto]" in text
    if sys.platform != "win32":  # Windows has no POSIX file modes
        assert path.stat().st_mode & 0o777 == 0o600


def test_failure_log_appends_and_starts_over_when_too_big(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    _fail("primero")
    _fail("segundo")
    text = (tmp_path / FAILURE_LOG).read_text(encoding="utf-8")
    assert "primero" in text and "segundo" in text
    (tmp_path / FAILURE_LOG).write_text("x" * (MAX_LOG_BYTES + 1), encoding="utf-8")
    _fail("tercero")
    text = (tmp_path / FAILURE_LOG).read_text(encoding="utf-8")
    assert "tercero" in text and "x" * 100 not in text


def test_failure_log_that_cannot_be_written_returns_none(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / FAILURE_LOG).mkdir()  # a folder where the file should be
    assert _fail("da igual") is None


def test_english_pass_uses_english_and_an_english_hint():
    model = FakeModel([" Hey Savia."])
    text = Transcriber("ruta", model=model).transcribe(np.zeros(1600, np.float32), language="en")
    kwargs = model.calls[0][1]
    assert kwargs["language"] == "en"
    assert "Hey Savia" in kwargs["initial_prompt"] and "Qué" not in kwargs["initial_prompt"]
    assert text == "Hey Savia."
