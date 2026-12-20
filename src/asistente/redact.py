# SPDX-License-Identifier: GPL-3.0-or-later
"""Hide secrets before text leaves the program (to a cloud model) or reaches the log.

Pattern based: an unusual secret format can slip through, so known secret values
(for example from the keyring) are also replaced verbatim via ``extra_secrets``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

HIDDEN = "[oculto]"
_MIN_EXTRA_LEN = 8

_PATTERNS = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.DOTALL
    ),
    re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"),  # OpenAI / OpenRouter / Stripe style
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # JWT
]

_LABELS = (
    r"contrase(?:ñ|n)a|clave|password|passcode|passwd|pwd|secret|secreto|"
    r"api[ _-]?key|access[ _-]?token|auth[ _-]?token|token|pin|cvv|cvc"
)
# "contraseña: hunter2", "mi clave es abc123", "api key = abc"
_LABELLED = re.compile(rf"(?i)\b({_LABELS})(\s*(?:\bes\b|\bis\b|:|=|-)\s*)(\S+)")
# "PIN 4821" (a bare number right after the label)
_LABELLED_NUM = re.compile(r"(?i)\b(pin|cvv|cvc)(\s+)(\d{3,8})\b")
# "Tu código de verificación es 482913", "Your OTP is 482913"
_OTP = re.compile(
    r"(?i)\b(otp|one[- ]time|verific\w+|confirm\w+|security|seguridad|login|auth\w*)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total, alt = total + d, not alt
    return total % 10 == 0


def _is_iban(candidate: str) -> bool:
    iban = candidate.replace(" ", "")
    if not 15 <= len(iban) <= 34:
        return False
    moved = iban[4:] + iban[:4]
    number = "".join(str(int(c, 36)) for c in moved)
    return int(number) % 97 == 1


def redact(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Return ``text`` with secrets, OTPs, card numbers and IBANs replaced by HIDDEN."""
    if not text:
        return text
    for value in sorted(
        {s for s in extra_secrets if len(s.strip()) >= _MIN_EXTRA_LEN}, key=len, reverse=True
    ):
        text = text.replace(value, HIDDEN)
    for pat in _PATTERNS:
        text = pat.sub(HIDDEN, text)
    text = _LABELLED.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _LABELLED_NUM.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _OTP.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _IBAN.sub(lambda m: HIDDEN if _is_iban(m.group(0)) else m.group(0), text)

    def card(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return HIDDEN if 13 <= len(digits) <= 19 and _luhn(digits) else m.group(0)

    return _CARD.sub(card, text)


def looks_secret(text: str) -> bool:
    return redact(text) != text
