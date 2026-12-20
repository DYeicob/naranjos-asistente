# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente.confirm import Confirmer, Pending, parse_answer


@pytest.mark.parametrize(
    "text",
    ["sí", "Sí.", "si", "adelante", "hazlo", "vale, hazlo", "confirmo", "sí, por favor", "¡Sí!"],
)
def test_yes_variants(text):
    assert parse_answer(text) == "yes"


@pytest.mark.parametrize("text", ["no", "No.", "cancela", "déjalo", "no, gracias"])
def test_no_variants(text):
    assert parse_answer(text) == "no"


@pytest.mark.parametrize(
    "text",
    [
        "vale",
        "ok",
        "sí, pero cambia el asunto",
        "sí envíalo a Pedro",
        "qué hora es",
        "",
        "no sé",
    ],
)
def test_ambiguous_is_other(text):
    assert parse_answer(text) == "other"


def _counter():
    calls = []

    def run():
        calls.append(1)
        return "hecho"

    return calls, Pending(say="¿Lo hago?", run=run)


def test_resolve_runs_only_on_yes():
    for answer, expected_calls, expected_text in (
        ("sí", 1, "hecho"),
        ("no", 0, "Cancelado."),
        ("vale", 0, None),
    ):
        calls, pending = _counter()
        c = Confirmer()
        c.hold(pending)
        assert c.resolve(answer) == expected_text
        assert len(calls) == expected_calls


def test_pending_is_dropped_after_any_answer():
    _, pending = _counter()
    c = Confirmer()
    c.hold(pending)
    assert c.pending is pending
    c.resolve("vale")
    assert c.pending is None


def test_resolve_without_pending_returns_none():
    assert Confirmer().resolve("sí") is None


def test_si_confirmo_is_a_yes():
    assert parse_answer("Sí, confirmo.") == "yes"
    assert parse_answer("sí confirmo") == "yes"


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Sí. Confirmo.", "yes"),  # Whisper writes full stops where people pause
        ("Vale. Sí, por favor.", "yes"),
        ("No. Gracias.", "no"),
        ("Sí. Pero abre otra.", "other"),
    ],
)
def test_full_stops_inside_the_answer_count_as_pauses(text, answer):
    assert parse_answer(text) == answer
