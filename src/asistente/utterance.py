# SPDX-License-Identifier: GPL-3.0-or-later
"""Decide when the user has finished speaking (energy based, no audio libraries)."""

from __future__ import annotations

from typing import Literal

import numpy as np

Status = Literal["continue", "done", "nothing"]


class UtteranceDetector:
    """Feed consecutive audio blocks; it says when to stop recording.

    - "done": voice was heard and then ``silence_seconds`` of quiet, or ``max_seconds`` passed.
    - "nothing": no voice at all for ``no_speech_seconds``.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        threshold: float = 0.015,
        silence_seconds: float = 1.0,
        max_seconds: float = 20.0,
        no_speech_seconds: float = 5.0,
    ) -> None:
        self._rate = sample_rate
        self._threshold = threshold
        self._silence = silence_seconds
        self._max = max_seconds
        self._no_speech = no_speech_seconds
        self._elapsed = 0.0
        self._quiet_run = 0.0
        self._heard_voice = False

    def feed(self, block: np.ndarray) -> Status:
        seconds = len(block) / self._rate
        self._elapsed += seconds
        rms = float(np.sqrt(np.mean(np.square(block.astype(np.float64))))) if len(block) else 0.0
        if rms >= self._threshold:
            self._heard_voice = True
            self._quiet_run = 0.0
        else:
            self._quiet_run += seconds
        if self._heard_voice:
            if self._elapsed >= self._max or self._quiet_run >= self._silence:
                return "done"
        elif self._elapsed >= self._no_speech:
            return "nothing"
        return "continue"
