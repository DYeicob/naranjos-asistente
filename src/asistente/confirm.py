# SPDX-License-Identifier: GPL-3.0-or-later
"""Confirmation of actions with effects: a closed list of Spanish yes/no phrases.

Matching is whole-sentence only. Anything else ("vale", "sí, pero cambia X") counts as
"other" and discards the pending action, so an ambiguous answer never runs anything.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Answer = Literal["yes", "no", "other"]

_YES = re.compile(
    r"(?:vale,? )?(?:si,? )?(?:si|claro|adelante|hazlo|dale|confirmo|confirmado)(?:,? por favor)?"
)
_NO = re.compile(r"(?:no|cancela|cancelar|dejalo|olvidalo)(?:,? gracias)?")


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", text).strip()
    # Whisper writes a full stop where people pause ("Sí. Confirmo."): treat it as a comma.
    return re.sub(r"\s*[.;:!?¡¿…]+\s*", ", ", text)


def parse_answer(text: str) -> Answer:
    norm = _normalize(text)
    if _YES.fullmatch(norm):
        return "yes"
    if _NO.fullmatch(norm):
        return "no"
    return "other"


@dataclass
class Pending:
    """An action prepared by a tool. ``say`` is written by code, never by the model."""

    say: str
    run: Callable[[], str]


class Confirmer:
    def __init__(self) -> None:
        self.pending: Pending | None = None

    def hold(self, pending: Pending) -> None:
        self.pending = pending

    def resolve(self, user_text: str) -> str | None:
        """Handle the answer to the pending action. The pending action is always dropped."""
        pending, self.pending = self.pending, None
        if pending is None:
            return None
        answer = parse_answer(user_text)
        if answer == "yes":
            return pending.run()
        if answer == "no":
            return "Cancelado."
        return None
