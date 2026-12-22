# SPDX-License-Identifier: GPL-3.0-or-later
"""Microphone input and speaker output (``sounddevice``). Audio lives only in memory."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

import numpy as np

from asistente.utterance import UtteranceDetector

BLOCK_FRAMES = 480  # 30 ms at 16 kHz


class AudioError(Exception):
    """Audio hardware or library problem; the message is meant for the user."""


def _import_sounddevice() -> Any:
    import sounddevice

    return sounddevice


def _load(sd_module: Any) -> Any:
    if sd_module is not None:
        return sd_module
    try:
        return _import_sounddevice()
    except (OSError, ImportError):
        raise AudioError(portaudio_hint(sys.platform)) from None


def portaudio_hint(platform: str) -> str:
    """What to do when PortAudio cannot be loaded, for this system."""
    if platform in ("win32", "darwin"):
        # The sounddevice wheel ships PortAudio there, so the install itself is broken.
        return (
            "No puedo cargar el audio (PortAudio). Reinstálame con: pipx reinstall "
            "naranjos-asistente (o uv sync si me usas desde el código)."
        )
    return (
        "Falta PortAudio, la biblioteca de audio del sistema: libportaudio2 en Debian/Ubuntu, "
        "portaudio en Arch, o su receta de zumo en NaranjOS."
    )


def ensure_available(sd_module: Any = None) -> None:
    """Raise AudioError if the audio library cannot be loaded."""
    _load(sd_module)


def _errors(sd: Any) -> tuple[type[BaseException], ...]:
    return (OSError, ValueError, getattr(sd, "PortAudioError", OSError))


class AudioIn:
    def __init__(
        self,
        device: int | str | None = None,
        sample_rate: int = 16000,
        sd_module: Any = None,
        silence_seconds: float = 1.5,
        on_ready: Callable[[], None] | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> None:
        self._device = device
        self._rate = sample_rate
        self._sd = sd_module
        self._silence_seconds = silence_seconds
        self._on_ready = on_ready
        self._on_level = on_level  # RMS of each block, for Savia's leaf

    def record_utterance(self) -> np.ndarray | None:
        """Record until the user stops talking. None if nothing was heard."""
        sd = _load(self._sd)
        detector = UtteranceDetector(self._rate, silence_seconds=self._silence_seconds)
        blocks: list[np.ndarray] = []
        try:
            with sd.InputStream(
                samplerate=self._rate,
                channels=1,
                dtype="float32",
                blocksize=BLOCK_FRAMES,
                device=self._device,
            ) as stream:
                if self._on_ready:
                    self._on_ready()
                while True:
                    data, _overflowed = stream.read(BLOCK_FRAMES)
                    block = np.asarray(data, dtype=np.float32).reshape(-1)
                    blocks.append(block)
                    if self._on_level:
                        self._on_level(_rms(block))
                    status = detector.feed(block)
                    if status == "done":
                        return np.concatenate(blocks)
                    if status == "nothing":
                        return None
        except _errors(sd):
            raise AudioError(
                "No puedo usar el micrófono. Comprueba que está conectado y que no lo usa otra aplicación."
            ) from None


def _rms(block: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(block, dtype=np.float64)))) if len(block) else 0.0


def levels(audio: np.ndarray, sample_rate: int, step: float = 0.03) -> list[float]:
    """RMS of each ``step``-second slice (a short tail is dropped, unless it is all there is)."""
    data = np.asarray(audio, dtype=np.float32).reshape(-1)
    size = max(1, int(sample_rate * step))
    count = len(data) // size
    if count == 0:
        return [_rms(data)] if len(data) else []
    slices = data[: count * size].reshape(count, size).astype(np.float64)
    return np.sqrt(np.mean(np.square(slices), axis=1)).tolist()


class AudioOut:
    def __init__(self, device: int | str | None = None, sd_module: Any = None) -> None:
        self._device = device
        self._sd = sd_module

    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        """Play and block until finished."""
        sd = _load(self._sd)
        try:
            sd.play(np.asarray(audio, dtype=np.float32), sample_rate, device=self._device)
            sd.wait()
        except _errors(sd):
            raise AudioError(
                "No puedo reproducir el audio por el altavoz. Comprueba la salida de sonido."
            ) from None
