# SPDX-License-Identifier: GPL-3.0-or-later
"""Wake phrase detection on a transcript: "Oye naranjos, ¿qué hora es?" -> "¿qué hora es?".

Matching ignores case, accents and punctuation, and tolerates one wrong letter per ten letters of
the phrase (Whisper may write "naranjo"). Up to two other words may come before it
("Eh, oye naranjos…"). Only the letters a-z and digits are compared (accents are removed).
"""

from __future__ import annotations

import re
import unicodedata

DEFAULT_WAKE = "oye naranjos"
_MAX_FILLERS = 2
_LEAD_PUNCT = " \t,.;:!¡-—…"


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", text)


def comparable(phrase: str) -> str:
    """The part of a phrase that matching looks at (empty if nothing is comparable)."""
    return _norm(phrase)


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance: letters to add, remove or change to turn a into b."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def split_wake(text: str, phrase: str) -> str | None:
    """The command after the wake phrase ('' if none), or None if the phrase is not there."""
    target = _norm(phrase)
    if not target:
        return None
    allowed = len(target) // 10
    n_words = len(phrase.split())
    tokens = text.split()
    words = [(i, _norm(t)) for i, t in enumerate(tokens) if _norm(t)]
    for start in range(min(_MAX_FILLERS, len(words) - 1) + 1):
        for size in (n_words, n_words - 1, n_words + 1):
            chunk = words[start : start + size]
            if size < 1 or len(chunk) < size:
                continue
            if edit_distance("".join(w for _, w in chunk), target) <= allowed:
                last = chunk[-1][0]
                return " ".join(tokens[last + 1 :]).lstrip(_LEAD_PUNCT)
    return None
