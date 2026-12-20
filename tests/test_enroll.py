# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np

from asistente.enroll import PHRASES, run_enroll
from asistente.speaker import load_profile

RATE = 16000


def _voice(tag, seconds=2.0):
    return np.full(int(RATE * seconds), tag, dtype=np.float32)


class Mic:
    def __init__(self, script):
        self.script = list(script)

    def record_utterance(self):
        return self.script.pop(0)


class Emb:
    def embed(self, audio):
        tag = round(float(audio[0]), 2)
        return np.array([1.0, tag, 0.0], dtype=np.float32)


def _run(tmp_path, script, answers):
    feed = iter(answers)
    printed = []
    path = tmp_path / "voz-dueno.npy"
    code = run_enroll(Mic(script), Emb(), path, lambda p="": next(feed), printed.append)
    return code, path, printed


def test_records_every_phrase_and_saves_after_yes(tmp_path):
    script = [_voice(0.1)] * len(PHRASES)
    code, path, printed = _run(tmp_path, script, [""] * len(PHRASES) + ["s"])
    assert code == 0
    assert load_profile(path) is not None
    assert any(PHRASES[0] in line for line in printed)
    assert any("umbral" in line.lower() for line in printed)


def test_does_not_save_when_the_user_says_no(tmp_path):
    script = [_voice(0.1)] * len(PHRASES)
    code, path, _ = _run(tmp_path, script, [""] * len(PHRASES) + ["n"])
    assert code == 1
    assert not path.exists()


def test_silence_or_too_short_asks_again(tmp_path):
    script = [None, _voice(0.1, seconds=0.5)] + [_voice(0.1)] * len(PHRASES)
    code, _, printed = _run(tmp_path, script, [""] * (len(PHRASES) + 2) + ["s"])
    assert code == 0
    assert sum("repite" in line.lower() for line in printed) == 2


def test_gives_up_after_three_failed_tries_of_one_phrase(tmp_path):
    code, path, _ = _run(tmp_path, [None, None, None], ["", "", ""])
    assert code == 1
    assert not path.exists()


def test_ctrl_c_or_eof_cancels_without_saving(tmp_path):
    def stop(prompt=""):
        raise EOFError

    path = tmp_path / "voz-dueno.npy"
    assert run_enroll(Mic([]), Emb(), path, stop, print) == 1
    assert not path.exists()


class AngleEmb:
    """Each phrase gets a unit vector at its own angle: lets a test set how alike they are."""

    def __init__(self, degrees):
        self.degrees = list(degrees)

    def embed(self, audio):
        a = np.radians(self.degrees.pop(0))
        return np.array([np.cos(a), np.sin(a), 0.0], dtype=np.float32)


def _suggested(printed):
    line = next(x for x in printed if x.startswith("Umbral recomendado"))
    return float(line.split()[2])


def _enroll_with(tmp_path, degrees):
    feed = iter([""] * len(PHRASES) + ["s"])
    printed = []
    mic = Mic([_voice(0.1)] * len(PHRASES))
    run_enroll(mic, AngleEmb(degrees), tmp_path / "v.npy", lambda p="": next(feed), printed.append)
    return _suggested(printed)


def test_consistent_voice_gets_the_default_threshold(tmp_path):
    # Short answers like "sí, confirmo" score well below full sentences, so never above 0.5.
    assert _enroll_with(tmp_path, [0, 2, 4, 6, 8]) == 0.5


def test_threshold_is_judged_against_the_other_phrases(tmp_path):
    # Leave-one-out: the 60° phrase is compared with the print of the other four (about 0.5),
    # not with a print that already contains it.
    assert _enroll_with(tmp_path, [0, 0, 0, 0, 60]) == 0.3
