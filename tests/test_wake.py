# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente.wake import DEFAULT_WAKE, split_wake


@pytest.mark.parametrize(
    ("text", "rest"),
    [
        ("Oye naranjos, ¿qué hora es?", "¿qué hora es?"),
        ("oye naranjos qué tiempo hace en Vigo", "qué tiempo hace en Vigo"),
        ("Oye, naranjos.", ""),
        ("OYE NARANJOS", ""),
        ("Oye naranjo, abre campus", "abre campus"),  # one letter off still counts
        ("Oye, Naranjos. Abre canpus.", "Abre canpus."),
        ("Eh, oye naranjos: abre campus", "abre campus"),  # a short filler before it
    ],
)
def test_wake_phrase_at_the_start_returns_the_rest(text, rest):
    assert split_wake(text, DEFAULT_WAKE) == rest


@pytest.mark.parametrize(
    "text",
    [
        "¿Qué hora es?",
        "",
        "Le dije a los naranjos que oye mal",
        "mañana te llamo, oye, y hablamos de los naranjos",  # words present but far apart
        "Oye, naranja, ¿qué hora es?",  # two letters off: not the wake phrase
        "Oye, ¿vienes?",
        "naranjos",
    ],
)
def test_no_wake_phrase_returns_none(text):
    assert split_wake(text, DEFAULT_WAKE) is None


def test_custom_single_word_phrase():
    assert split_wake("Naranjo, pon música", "naranjo") == "pon música"
    assert split_wake("naranja pon música", "naranjo") is None
