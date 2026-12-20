# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente.redact import HIDDEN, looks_secret, redact


@pytest.mark.parametrize(
    "secret",
    [
        "sk-or-v1-abcdefghijklmnopqrstuvwx",
        "ghp_" + "a1B2c3D4e5" * 3 + "a1B2c3",
        "AKIAABCDEFGHIJKLMNOP",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
        "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBg\n-----END PRIVATE KEY-----",
    ],
)
def test_hides_api_keys(secret):
    out = redact(f"mira esto {secret} fin")
    assert secret not in out
    assert HIDDEN in out


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("contraseña: hunter2", "hunter2"),
        ("mi clave es abc123", "abc123"),
        ("PIN 4821", "4821"),
        ("password: x9y8z7", "x9y8z7"),
        ("api key = abcdef", "abcdef"),
    ],
)
def test_hides_labelled_values_es_en(text, secret):
    out = redact(text)
    assert secret not in out
    assert HIDDEN in out


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Tu código de verificación es 482913", "482913"),
        ("Your OTP is 482913, valid 10 minutes", "482913"),
    ],
)
def test_hides_otp(text, code):
    out = redact(text)
    assert code not in out
    assert HIDDEN in out


def test_hides_cards_with_luhn():
    out = redact("tarjeta 4111 1111 1111 1111 caduca 12/30")
    assert "4111" not in out
    assert HIDDEN in out


def test_hides_iban():
    out = redact("mi cuenta ES91 2100 0418 4502 0005 1332 gracias")
    assert "2100" not in out
    assert HIDDEN in out


def test_hides_extra_secrets():
    out = redact("el valor zzzz-my-own-value-123 aquí", extra_secrets=["zzzz-my-own-value-123"])
    assert "zzzz" not in out
    assert HIDDEN in out


def test_ignores_short_extra_secrets():
    assert redact("hola abc", extra_secrets=["abc"]) == "hola abc"


@pytest.mark.parametrize(
    "safe",
    [
        "Reunión a las 10:30 el 12 de marzo de 2026",
        "Pedido 1234567812345678 enviado",
        "Hace 24 grados en Pune",
    ],
)
def test_leaves_normal_text(safe):
    assert redact(safe) == safe
    assert not looks_secret(safe)


def test_empty_input():
    assert redact("") == ""
