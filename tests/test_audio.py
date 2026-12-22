# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from asistente import audio
from asistente.audio import AudioError, AudioIn, AudioOut

SR = 16000
BLOCK = 480


class FakePortAudioError(Exception):
    pass


class FakeStream:
    def __init__(self, blocks):
        self._blocks = iter(blocks)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, frames):
        block = next(self._blocks, None)
        if block is None:
            block = np.zeros(frames, dtype=np.float32)  # silence forever
        return block.reshape(-1, 1), False


class FakeSD:
    PortAudioError = FakePortAudioError

    def __init__(self, blocks=(), open_error=None, play_error=None):
        self._blocks = list(blocks)
        self._open_error = open_error
        self._play_error = play_error
        self.opened = []
        self.events = []

    def InputStream(self, **kwargs):
        self.opened.append(kwargs)
        if self._open_error:
            raise self._open_error
        return FakeStream(self._blocks)

    def play(self, data, samplerate=None, device=None):
        if self._play_error:
            raise self._play_error
        self.events.append(("play", len(data), samplerate, device))

    def wait(self):
        self.events.append(("wait",))


def _voice(seconds):
    return [np.full(BLOCK, 0.1, dtype=np.float32) for _ in range(int(seconds * SR / BLOCK))]


def test_record_returns_audio_until_silence():
    sd = FakeSD(blocks=_voice(1.0))
    out = AudioIn(sd_module=sd).record_utterance()
    assert out is not None
    assert out.dtype == np.float32
    assert out.ndim == 1
    assert len(out) >= SR  # at least the second of voice
    assert float(np.max(np.abs(out))) == pytest.approx(0.1)
    assert sd.opened[0]["samplerate"] == SR
    assert sd.opened[0]["channels"] == 1


def test_record_returns_none_when_nothing_heard():
    assert AudioIn(sd_module=FakeSD()).record_utterance() is None


def test_record_caps_at_max_seconds():
    out = AudioIn(sd_module=FakeSD(blocks=_voice(30.0))).record_utterance()
    assert out is not None
    assert len(out) <= 21 * SR


def test_device_is_passed_to_the_stream():
    sd = FakeSD()
    AudioIn(device="pulse", sd_module=sd).record_utterance()
    assert sd.opened[0]["device"] == "pulse"


def test_mic_open_failure_raises_audio_error():
    sd = FakeSD(open_error=FakePortAudioError("Invalid device"))
    with pytest.raises(AudioError) as exc:
        AudioIn(sd_module=sd).record_utterance()
    assert "micrófono" in str(exc.value)
    assert "Traceback" not in str(exc.value)


def test_missing_portaudio_raises_audio_error(monkeypatch):
    def boom():
        raise OSError("PortAudio library not found")

    monkeypatch.setattr(audio, "_import_sounddevice", boom)
    with pytest.raises(AudioError) as exc:
        AudioIn().record_utterance()
    assert "PortAudio" in str(exc.value)


def test_play_calls_sd_play_then_wait():
    sd = FakeSD()
    AudioOut(device=3, sd_module=sd).play(np.zeros(100, dtype=np.float32), 22050)
    assert sd.events == [("play", 100, 22050, 3), ("wait",)]


def test_play_failure_raises_audio_error():
    sd = FakeSD(play_error=FakePortAudioError("no output"))
    with pytest.raises(AudioError) as exc:
        AudioOut(sd_module=sd).play(np.zeros(10, dtype=np.float32), 22050)
    assert "altavoz" in str(exc.value)


def _pause_then_voice():
    silence = [np.zeros(BLOCK, dtype=np.float32) for _ in range(int(1.2 * SR / BLOCK))]
    return _voice(1.0) + silence + _voice(1.0)


def test_record_utterance_cuts_at_a_short_silence_setting():
    sd = FakeSD(blocks=_pause_then_voice())
    out = AudioIn(sd_module=sd, silence_seconds=1.0).record_utterance()
    assert len(out) / SR < 2.5  # stopped inside the 1.2 s pause


def test_record_utterance_waits_through_a_pause_with_a_long_silence_setting():
    sd = FakeSD(blocks=_pause_then_voice())
    out = AudioIn(sd_module=sd, silence_seconds=2.0).record_utterance()
    assert len(out) / SR > 3.0  # kept the words after the pause


def test_on_ready_is_called_once_after_the_microphone_is_open():
    sd = FakeSD(blocks=_voice(0.3))
    seen = []
    AudioIn(sd_module=sd, on_ready=lambda: seen.append(len(sd.opened))).record_utterance()
    assert seen == [1]


def test_on_ready_is_not_called_when_the_microphone_cannot_open():
    sd = FakeSD(open_error=FakePortAudioError("busy"))
    seen = []
    with pytest.raises(AudioError):
        AudioIn(sd_module=sd, on_ready=lambda: seen.append(1)).record_utterance()
    assert seen == []


def test_missing_portaudio_hint_depends_on_the_system():
    assert "libportaudio2" in audio.portaudio_hint("linux")
    assert "zumo" in audio.portaudio_hint("linux")
    for system in ("win32", "darwin"):  # the sounddevice wheel ships PortAudio there
        hint = audio.portaudio_hint(system)
        assert "pipx reinstall naranjos-asistente" in hint and "uv sync" in hint
        assert "libportaudio2" not in hint


def test_record_reports_the_level_of_every_block():
    seen = []
    AudioIn(sd_module=FakeSD(blocks=_voice(1.0)), on_level=seen.append).record_utterance()
    assert len(seen) >= SR // BLOCK
    assert seen[0] == pytest.approx(0.1)
    assert seen[-1] == 0.0  # the silence at the end


def test_levels_gives_the_rms_of_each_30_ms_slice():
    rate = 1000
    data = np.concatenate([np.full(30, 0.5), np.zeros(30), np.full(10, 0.2)]).astype(np.float32)
    assert audio.levels(data, rate) == pytest.approx([0.5, 0.0])  # the short tail is dropped
    assert audio.levels(np.zeros(0, dtype=np.float32), rate) == []
