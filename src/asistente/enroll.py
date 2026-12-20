# SPDX-License-Identifier: GPL-3.0-or-later
"""Guided enrolment of the owner's voice: read a few sentences, save the voice print."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from asistente.audio import AudioError
from asistente.speaker import RATE, EmbedderLike, SpeakerError, save_profile, voiced

PHRASES = (
    "Hoy hace un día estupendo para salir a pasear por la ciudad.",
    "Asistente, recuérdame comprar pan, leche y naranjas mañana.",
    "El veloz murciélago hindú comía feliz cardillo y kiwi.",
    "Abre la página de la universidad y dime qué tiempo hace.",
    "Vale, sí, por favor, confirmo que quiero hacerlo ahora mismo.",
)
_MIN_SECONDS = 1.5
_TRIES = 3
_YES = {"s", "si", "sí", "y", "yes"}
_DEFAULT_THRESHOLD = 0.5


def _leave_one_out(vectors: np.ndarray) -> np.ndarray:
    """Each phrase against the print of the others: an honest guess of a new phrase's score."""
    scores = []
    for i in range(len(vectors)):
        others = np.delete(vectors, i, axis=0).mean(axis=0)
        scores.append(float(vectors[i] @ (others / np.linalg.norm(others))))
    return np.array(scores)


def run_enroll(
    audio_in: Any,
    embedder: EmbedderLike,
    path: Path,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> int:
    print_fn(
        f"Alta de tu voz: vas a leer {len(PHRASES)} frases en voz alta, con tu voz normal y en un "
        "sitio tranquilo. El audio no se guarda: solo una huella numérica de tu voz."
    )
    try:
        samples = []
        for number, phrase in enumerate(PHRASES, 1):
            print_fn(f"Frase {number} de {len(PHRASES)}: «{phrase}»")
            sample = _one(audio_in, embedder, input_fn, print_fn)
            if sample is None:
                print_fn("No he podido grabar esa frase. Inténtalo otra vez más tarde.")
                return 1
            samples.append(sample)
        vectors = np.stack(samples)
        mean = vectors.mean(axis=0)
        mean = mean / np.linalg.norm(mean)
        scores = _leave_one_out(vectors)
        print_fn(
            "Parecido de cada frase con la huella de las demás: "
            + " ".join(f"{x:.2f}" for x in scores)
        )
        # A new phrase scores lower than these (short answers like «sí, confirmo» around
        # 0.25 lower in tests with synthetic voices), so leave a wide margin and never go above
        # the default.
        suggested = round(min(_DEFAULT_THRESHOLD, max(0.3, float(scores.min()) - 0.3)), 2)
        print_fn(
            f"Umbral recomendado: {suggested:.2f} (en config.toml: [voz] umbral_dueno). "
            "Más alto = más seguro, pero puede no reconocerte; más bajo = al revés."
        )
        answer = input_fn("¿Guardo tu voz? (s/n): ")
    except (EOFError, KeyboardInterrupt):
        print_fn("Alta cancelada; no he guardado nada.")
        return 1
    if answer.strip().lower() not in _YES:
        print_fn("No he guardado nada.")
        return 1
    try:
        save_profile(path, mean)
    except (OSError, SpeakerError) as exc:
        print_fn(f"No he podido guardar tu voz: {exc}")
        return 1
    print_fn(f"Voz guardada en {path}. Para darla de baja, borra ese archivo.")
    return 0


def _one(
    audio_in: Any,
    embedder: EmbedderLike,
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> np.ndarray | None:
    for _ in range(_TRIES):
        input_fn("Pulsa Enter y léela en voz alta: ")
        try:
            audio = audio_in.record_utterance()
        except AudioError as exc:
            print_fn(str(exc))
            continue
        speech = voiced(audio) if audio is not None else np.zeros(0, dtype=np.float32)
        if len(speech) < _MIN_SECONDS * RATE:
            print_fn("No te he oído bien; repite la frase.")
            continue
        try:
            vec = np.asarray(embedder.embed(speech), dtype=np.float32)
        except Exception:  # noqa: BLE001 - a model failure ends this try, not the program
            print_fn("No he podido analizar la grabación; repite la frase.")
            continue
        return vec / np.linalg.norm(vec)
    return None
