# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from asistente.speaker import (
    Embedder,
    SpeakerCheck,
    SpeakerError,
    fbank,
    load_profile,
    save_profile,
)

RATE = 16000


def _tone(freq, seconds=1.0, amp=0.3):
    t = np.arange(int(RATE * seconds)) / RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_fbank_shape_follows_kaldi_framing():
    feats = fbank(_tone(440, 1.0))
    assert feats.shape == (1 + (RATE - 400) // 160, 80)  # 25 ms frames every 10 ms
    assert feats.dtype == np.float32


def test_fbank_is_mean_normalised_per_bin():
    feats = fbank(_tone(440, 1.0) + _tone(2000, 1.0, 0.05))
    assert np.allclose(feats.mean(axis=0), 0.0, atol=1e-4)


def test_fbank_energy_lands_in_the_right_band():
    low = fbank(_tone(300), cmn=False).mean(axis=0)
    high = fbank(_tone(4000), cmn=False).mean(axis=0)
    assert np.argmax(low) < 20 < np.argmax(high)


def test_fbank_rejects_too_short_audio():
    with pytest.raises(SpeakerError):
        fbank(np.zeros(200, dtype=np.float32))


class FakeSession:
    """Embedding = first 4 mean feature values: enough to tell two tones apart."""

    def __init__(self):
        self.inputs = []

    class _Arg:
        def __init__(self, name):
            self.name = name

    def get_inputs(self):
        return [self._Arg("feats")]

    def get_outputs(self):
        return [self._Arg("embs")]

    def run(self, names, feed):
        x = feed["feats"]
        self.inputs.append(x)
        return [np.abs(x).mean(axis=1)[:, :8] + np.arange(8)]


def test_embedder_feeds_batched_features_and_returns_a_unit_vector():
    session = FakeSession()
    emb = Embedder("modelo.onnx", session=session).embed(_tone(440))
    assert session.inputs[0].shape == (1, 98, 80)
    assert session.inputs[0].dtype == np.float32
    assert emb.shape == (8,)
    assert np.isclose(np.linalg.norm(emb), 1.0)


class TableEmbedder:
    """Maps a fake audio's first sample to a fixed embedding."""

    def __init__(self, table):
        self.table = table

    def embed(self, audio):
        return np.asarray(self.table[round(float(audio[0]), 1)], dtype=np.float32)


def _audio(tag, seconds=2.0):
    return np.full(int(RATE * seconds), tag, dtype=np.float32)


def test_speaker_check_accepts_owner_and_rejects_others():
    owner = np.array([1.0, 0.0, 0.0])
    emb = TableEmbedder({0.1: [0.9, 0.1, 0.0], 0.2: [0.0, 1.0, 0.0]})
    check = SpeakerCheck(emb, owner, threshold=0.5)
    assert check.is_owner(_audio(0.1)) is True
    assert check.is_owner(_audio(0.2)) is False


def test_speaker_check_rejects_missing_or_too_short_audio():
    check = SpeakerCheck(TableEmbedder({0.1: [1, 0, 0]}), np.array([1.0, 0, 0]), 0.5)
    assert check.is_owner(None) is False
    assert check.is_owner(_audio(0.1, seconds=0.3)) is False


def test_speaker_check_failure_counts_as_not_owner():
    class Broken:
        def embed(self, audio):
            raise RuntimeError("onnx")

    assert SpeakerCheck(Broken(), np.array([1.0]), 0.5).is_owner(_audio(0.1)) is False


def test_profile_roundtrip_is_private_and_pickle_free(tmp_path):
    path = tmp_path / "voz-dueno.npy"
    save_profile(path, np.array([3.0, 4.0]))
    loaded = load_profile(path)
    assert np.allclose(loaded, [0.6, 0.8])
    import os
    import sys

    if sys.platform != "win32":
        assert os.stat(path).st_mode & 0o077 == 0
    assert load_profile(tmp_path / "no-existe.npy") is None


def test_load_profile_rejects_garbage(tmp_path):
    path = tmp_path / "voz-dueno.npy"
    path.write_bytes(b"no es numpy")
    with pytest.raises(SpeakerError):
        load_profile(path)


def test_load_profile_rejects_an_npz_archive(tmp_path):
    path = tmp_path / "voz-dueno.npy"
    with path.open("wb") as handle:
        np.savez(handle, a=np.ones(3))
    with pytest.raises(SpeakerError):
        load_profile(path)


def test_profile_of_another_size_is_reported_not_silently_rejected():
    check = SpeakerCheck(TableEmbedder({0.1: [1.0, 0.0, 0.0]}), np.ones(256), 0.5)
    with pytest.raises(SpeakerError, match="alta"):
        check.score(_audio(0.1))
