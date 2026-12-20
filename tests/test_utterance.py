# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np

from asistente.utterance import UtteranceDetector

SR = 16000
BLOCK = 480  # 30 ms
VOICE = np.full(BLOCK, 0.1, dtype=np.float32)
QUIET = np.zeros(BLOCK, dtype=np.float32)


def _feed(detector, block, seconds):
    """Feed blocks for `seconds`; return the first non-'continue' status (or 'continue')."""
    for _ in range(int(seconds * SR / BLOCK)):
        status = detector.feed(block)
        if status != "continue":
            return status
    return "continue"


def test_silence_only_gives_nothing_after_5s():
    d = UtteranceDetector(SR)
    assert _feed(d, QUIET, 4.5) == "continue"
    assert _feed(d, QUIET, 1.0) == "nothing"


def test_speech_then_one_second_silence_is_done():
    d = UtteranceDetector(SR)
    assert _feed(d, VOICE, 1.0) == "continue"
    assert _feed(d, QUIET, 0.9) == "continue"
    assert _feed(d, QUIET, 0.3) == "done"


def test_short_pause_inside_speech_does_not_end():
    d = UtteranceDetector(SR)
    assert _feed(d, VOICE, 1.0) == "continue"
    assert _feed(d, QUIET, 0.5) == "continue"
    assert _feed(d, VOICE, 1.0) == "continue"
    assert _feed(d, QUIET, 1.2) == "done"


def test_continuous_speech_stops_at_max_seconds():
    d = UtteranceDetector(SR)
    assert _feed(d, VOICE, 19.0) == "continue"
    assert _feed(d, VOICE, 2.0) == "done"


def test_noise_below_threshold_is_not_speech():
    d = UtteranceDetector(SR)
    noise = np.full(BLOCK, 0.005, dtype=np.float32)
    assert _feed(d, noise, 6.0) == "nothing"


def test_state_resets_with_new_instance():
    first = UtteranceDetector(SR)
    _feed(first, VOICE, 1.0)
    assert _feed(first, QUIET, 1.2) == "done"
    second = UtteranceDetector(SR)
    assert _feed(second, QUIET, 0.5) == "continue"
