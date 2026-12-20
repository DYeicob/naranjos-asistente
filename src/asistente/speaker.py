# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner voice check: a speaker embedding (WeSpeaker ResNet34, ONNX) compared by cosine.

Features follow Kaldi's 80-bin log-mel filterbank (25 ms frames, 10 ms shift, povey window,
pre-emphasis 0.97, DC removal), as WeSpeaker was trained on, with per-utterance mean
normalisation. Enrolment and checks use this same code, so small differences from Kaldi's own
implementation affect both sides alike. The profile is a plain float array (no pickle).
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import numpy as np

RATE = 16000
_FRAME, _SHIFT, _NFFT, _MELS = 400, 160, 512, 80
_EPS = float(np.finfo(np.float32).eps)
_MIN_SAMPLES = RATE // 2  # less than half a second of voice is not enough to tell
_TRIM_BLOCK = 480  # 30 ms
_TRIM_RMS = 0.01


class SpeakerError(Exception):
    """The voice check cannot run (bad audio, model or profile); message for the user."""


def _mel(freq: Any) -> Any:
    return 1127.0 * np.log(1.0 + np.asarray(freq) / 700.0)


@lru_cache(maxsize=1)
def _mel_banks() -> np.ndarray:
    low, high = _mel(20.0), _mel(RATE / 2)
    delta = (high - low) / (_MELS + 1)
    bins = _mel((RATE / _NFFT) * np.arange(_NFFT // 2))
    left = low + np.arange(_MELS)[:, None] * delta
    center, right = left + delta, left + 2 * delta
    tri = np.minimum((bins - left) / (center - left), (right - bins) / (right - center))
    return np.pad(np.maximum(tri, 0.0), ((0, 0), (0, 1)))  # Nyquist bin gets no weight


@lru_cache(maxsize=1)
def _window() -> np.ndarray:
    n = np.arange(_FRAME)
    return np.power(0.5 - 0.5 * np.cos(2 * np.pi * n / (_FRAME - 1)), 0.85)


def fbank(audio: np.ndarray, cmn: bool = True) -> np.ndarray:
    """(frames, 80) log-mel features of 16 kHz mono float audio."""
    x = np.asarray(audio, dtype=np.float64).reshape(-1) * 32768.0
    if len(x) < _FRAME:
        raise SpeakerError("El audio es demasiado corto.")
    count = 1 + (len(x) - _FRAME) // _SHIFT
    frames = x[np.arange(_FRAME)[None, :] + _SHIFT * np.arange(count)[:, None]]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames = frames - 0.97 * np.concatenate([frames[:, :1], frames[:, :-1]], axis=1)
    power = np.abs(np.fft.rfft(frames * _window(), n=_NFFT)) ** 2
    feats = np.log(np.maximum(power @ _mel_banks().T, _EPS))
    if cmn:
        feats = feats - feats.mean(axis=0)
    return feats.astype(np.float32)


def voiced(audio: np.ndarray) -> np.ndarray:
    """Drop the quiet blocks at both ends (the recorder keeps the closing silence)."""
    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    blocks = len(x) // _TRIM_BLOCK
    if blocks == 0:
        return x
    rms = np.sqrt(np.mean(x[: blocks * _TRIM_BLOCK].reshape(blocks, -1) ** 2, axis=1))
    loud = np.flatnonzero(rms >= _TRIM_RMS)
    if len(loud) == 0:
        return x[:0]
    return x[loud[0] * _TRIM_BLOCK : (loud[-1] + 1) * _TRIM_BLOCK]


def _unit(vec: np.ndarray) -> np.ndarray:
    vec = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vec))
    if not np.isfinite(norm) or norm == 0.0:
        raise SpeakerError("La huella de voz no es válida.")
    return vec / norm


class EmbedderLike(Protocol):
    def embed(self, audio: np.ndarray) -> np.ndarray: ...


class Embedder:
    def __init__(self, model_path: str | Path, session: Any = None) -> None:
        self._path = Path(model_path)
        self._session = session

    def _load(self) -> Any:
        if self._session is None:
            import onnxruntime

            self._session = onnxruntime.InferenceSession(
                str(self._path), providers=["CPUExecutionProvider"]
            )
        return self._session

    def embed(self, audio: np.ndarray) -> np.ndarray:
        session = self._load()
        feats = fbank(audio)[None, :, :]
        out_name = session.get_outputs()[0].name
        result = session.run([out_name], {session.get_inputs()[0].name: feats})[0]
        return _unit(result[0])


class SpeakerCheck:
    def __init__(self, embedder: EmbedderLike, profile: np.ndarray, threshold: float) -> None:
        self._embedder = embedder
        self._profile = _unit(profile)
        self.threshold = threshold

    def score(self, audio: np.ndarray | None) -> float:
        """Cosine similarity to the owner (-1 when it cannot be computed)."""
        if audio is None:
            return -1.0
        speech = voiced(audio)
        if len(speech) < _MIN_SAMPLES:
            return -1.0
        try:
            embedding = _unit(self._embedder.embed(speech))
        except Exception:  # noqa: BLE001 - a failed check must count as "not the owner"
            return -1.0
        if embedding.shape != self._profile.shape:
            raise SpeakerError(
                "Tu huella de voz no encaja con el modelo. Repite el alta: --alta-voz"
            )
        return float(np.dot(embedding, self._profile))

    def is_owner(self, audio: np.ndarray | None) -> bool:
        return self.score(audio) >= self.threshold


def save_profile(path: Path, embedding: np.ndarray) -> None:
    """Write the owner's voice print (unit vector, owner-only file on POSIX)."""
    vec = _unit(embedding)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as handle:
        np.save(handle, vec, allow_pickle=False)
    if sys.platform != "win32":
        tmp.chmod(0o600)
    os.replace(tmp, path)


def load_profile(path: Path) -> np.ndarray | None:
    """The saved voice print, or None if there is none."""
    if not path.is_file():
        return None
    damaged = SpeakerError(f"El archivo de tu voz está dañado: {path}. Vuelve a darla de alta.")
    try:
        data = np.load(path, allow_pickle=False)
    except (OSError, ValueError, EOFError):
        raise damaged from None
    if not isinstance(data, np.ndarray):  # an .npz archive, not a single array
        data.close()
        raise damaged
    if data.ndim != 1 or not np.issubdtype(data.dtype, np.floating):
        raise damaged
    return _unit(data)
