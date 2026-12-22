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


# --- Savia: a list of phrases, prefix + name, with Whisper's usual spellings ----------------

from asistente.wake import DEFAULT_WAKES, split_any


def test_default_phrases_are_the_eight_combinations():
    assert set(DEFAULT_WAKES) == {
        f"{p} {n}" for p in ("oye", "despierta", "hey", "wake up") for n in ("savia", "naranjos")
    }


@pytest.mark.parametrize("phrase", sorted(DEFAULT_WAKES))
def test_each_default_phrase_wakes_with_a_command(phrase):
    assert split_any(f"{phrase.capitalize()}, ¿qué hora es?", DEFAULT_WAKES) == "¿qué hora es?"
    assert split_any(f"{phrase}.", DEFAULT_WAKES) == ""


@pytest.mark.parametrize(
    "text",
    [
        "Despierta, Savia.",
        "Oye sabía, qué hora es",
        "oye Sabia",
        "Oye salvia",
        "hoye saavia",
        "Oie Savia",
        "Ey, Savia",
        "Eh savia",
        "Hey, Salvia!",
        "Hei savia",
        "Ei naranjo",
        "Wake up, Savia.",
        "Wakeup naranjos",
        "Oye naranjo",
    ],
)
def test_whisper_spellings_of_the_default_phrases_wake(text):
    assert split_any(text, DEFAULT_WAKES) is not None


@pytest.mark.parametrize(
    "text",
    [
        "Fue una decisión sabia",
        "sabia",
        "Savia",
        "naranjos",
        "Naranjos.",
        "oye",
        "hey",
        "La savia de los árboles",
        "despierta",
    ],
)
def test_a_name_or_a_prefix_alone_does_not_wake(text):
    assert split_any(text, DEFAULT_WAKES) is None


def test_custom_phrases_still_match_on_their_own():
    assert split_any("Oye zumo, pon música", ("oye zumo",)) == "pon música"
    assert split_any("oye savia, pon música", ("oye zumo",)) is None
