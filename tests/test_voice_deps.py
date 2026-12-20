# SPDX-License-Identifier: GPL-3.0-or-later
import pytest


def test_voice_libraries_importable():
    import faster_whisper  # noqa: F401
    import numpy  # noqa: F401
    import piper_tts  # noqa: F401


def test_build_voice_deps_passes_silence_seconds_to_audio_in(monkeypatch, tmp_path):
    from asistente import audio, models, voice_cli
    from asistente.config import Config, VozConfig

    monkeypatch.setattr(audio, "ensure_available", lambda: None)
    monkeypatch.setattr(voice_cli, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(models, "whisper_ready", lambda *a: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a: True)
    monkeypatch.setattr(models, "ensure_whisper", lambda *a: tmp_path / "w")
    monkeypatch.setattr(models, "ensure_voice", lambda *a: tmp_path / "v.onnx")
    cfg = Config(backend="ollama", model="m", base_url="u", voz=VozConfig(silence_seconds=2.5))
    deps = voice_cli.build_voice_deps(cfg, input, print)
    assert deps.audio_in._silence_seconds == 2.5


def test_build_voice_deps_announces_when_the_microphone_is_ready(monkeypatch, tmp_path):
    from asistente import audio, models, voice_cli
    from asistente.config import Config

    monkeypatch.setattr(audio, "ensure_available", lambda: None)
    monkeypatch.setattr(voice_cli, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(models, "whisper_ready", lambda *a: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a: True)
    monkeypatch.setattr(models, "ensure_whisper", lambda *a: tmp_path / "w")
    monkeypatch.setattr(models, "ensure_voice", lambda *a: tmp_path / "v.onnx")
    printed = []
    cfg = Config(backend="ollama", model="m", base_url="u")
    deps = voice_cli.build_voice_deps(cfg, input, printed.append)
    deps.audio_in._on_ready()
    assert printed[-1] == "Ya puedes hablar."


def test_build_voice_deps_gives_site_names_to_whisper(monkeypatch, tmp_path):
    from asistente import audio, models, voice_cli
    from asistente.config import Config

    monkeypatch.setattr(audio, "ensure_available", lambda: None)
    monkeypatch.setattr(voice_cli, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(models, "whisper_ready", lambda *a: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a: True)
    monkeypatch.setattr(models, "ensure_whisper", lambda *a: tmp_path / "w")
    monkeypatch.setattr(models, "ensure_voice", lambda *a: tmp_path / "v.onnx")
    cfg = Config(
        backend="ollama", model="m", base_url="u", sites={"Campus": "https://campus.example"}
    )
    deps = voice_cli.build_voice_deps(cfg, input, print)
    assert "Campus" in deps.transcriber._prompt


def test_build_voice_deps_for_listening_mode(monkeypatch, tmp_path):
    from asistente import audio, models, voice_cli
    from asistente.config import Config

    monkeypatch.setattr(audio, "ensure_available", lambda: None)
    monkeypatch.setattr(voice_cli, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(models, "whisper_ready", lambda *a: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a: True)
    monkeypatch.setattr(models, "ensure_whisper", lambda *a: tmp_path / "w")
    monkeypatch.setattr(models, "ensure_voice", lambda *a: tmp_path / "v.onnx")
    cfg = Config(backend="local", model="m", base_url="u")
    deps = voice_cli.build_voice_deps(cfg, input, print, listening=True)
    assert deps.audio_in._on_ready is None  # no "Ya puedes hablar." every few seconds
    assert "oye naranjos" in deps.transcriber._prompt


def test_build_speaker_never_downloads(monkeypatch, tmp_path):
    import numpy as np

    from asistente import models, voice_cli
    from asistente.config import Config
    from asistente.speaker import save_profile

    monkeypatch.setattr(voice_cli, "data_dir", lambda: tmp_path)
    save_profile(tmp_path / voice_cli.PROFILE_FILE, np.ones(4))
    monkeypatch.setattr(models, "speaker_ready", lambda *a: True)
    monkeypatch.setattr(models, "ensure_speaker", lambda *a, **k: pytest.fail("download"))
    check = voice_cli.build_speaker(
        Config(backend="local", model="m", base_url="u"), tmp_path, print
    )
    assert check is not None
