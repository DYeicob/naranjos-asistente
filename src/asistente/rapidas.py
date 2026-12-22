# SPDX-License-Identifier: GPL-3.0-or-later
"""Quick commands: volume, music, brightness, lock, time, the user's apps, power off.

They are answered without the model: a closed table of whole Spanish sentences (after dropping
case, accents, punctuation and «por favor») maps to a fixed argument list. Only the user's own
words are matched, so nothing the model writes ever reaches a command line. A sentence that
merely contains an order («dime cómo se sube el volumen») does not match and goes to the model.
Power off and reboot return a Pending: they need a clear yes (and the owner's voice by voice).
Linux only for now; elsewhere only the time and the date answer.
"""

from __future__ import annotations

import re
import shutil
import subprocess  # nosec B404
import sys
import unicodedata
from collections.abc import Callable
from datetime import datetime
from typing import Any

from asistente.confirm import Pending

_SINK = "@DEFAULT_AUDIO_SINK@"
_PACKAGES = {
    "wpctl": "wireplumber",
    "playerctl": "playerctl",
    "brightnessctl": "brightnessctl",
    "loginctl": "systemd",
    "systemctl": "systemd",
    "gtk-launch": "gtk3",
}
_DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
_ONLY_LINUX = "Eso de momento solo lo sé hacer en Linux."
_PC = r"(?:el )?(?:equipo|ordenador|pc|portatil)"
_LEVEL = r"(?:pon )?(?:el )?{what} (?:al|a) (\d{{1,3}})(?: por ciento)?"
_VOLUME = ["wpctl", "set-volume", "-l", "1.0", _SINK]

# (pattern, name, argv or a function of the match, answer); argv None = answered by code.
_TABLE: list[tuple[str, str, Any, Any]] = [
    (r"(?:sube|subeme) (?:un poco )?el volumen", "volumen", [*_VOLUME, "5%+"], "Subo el volumen."),
    (r"(?:baja|bajame) (?:un poco )?el volumen", "volumen", [*_VOLUME, "5%-"], "Bajo el volumen."),
    (
        _LEVEL.format(what="volumen"),
        "volumen",
        lambda n: [*_VOLUME, f"{n}%"],
        lambda n: f"Volumen al {n} %.",
    ),
    (
        r"silencio|silencia(?:lo)?|ponlo en silencio|quita el sonido",
        "silencio",
        ["wpctl", "set-mute", _SINK, "1"],
        "Silenciado.",
    ),
    (
        r"quita el silencio|activa el sonido|vuelve a poner el sonido",
        "silencio",
        ["wpctl", "set-mute", _SINK, "0"],
        "Sonido activado.",
    ),
    (r"pausa|pon pausa|pausa la musica|para la musica", "musica", ["playerctl", "pause"], "Pausa."),
    (
        r"sigue|continua|reanuda|sigue la musica|pon la musica",
        "musica",
        ["playerctl", "play"],
        "Sigo.",
    ),
    (
        r"(?:la )?siguiente(?: cancion)?|pasa de cancion",
        "musica",
        ["playerctl", "next"],
        "Siguiente.",
    ),
    (
        r"(?:la )?anterior|(?:la )?cancion anterior",
        "musica",
        ["playerctl", "previous"],
        "Anterior.",
    ),
    (
        _LEVEL.format(what="brillo"),
        "brillo",
        lambda n: ["brightnessctl", "set", f"{n}%"],
        lambda n: f"Brillo al {n} %.",
    ),
    (r"sube (?:un poco )?el brillo", "brillo", ["brightnessctl", "set", "+10%"], "Subo el brillo."),
    (r"baja (?:un poco )?el brillo", "brillo", ["brightnessctl", "set", "10%-"], "Bajo el brillo."),
    (
        rf"bloquea (?:{_PC}|la pantalla)",
        "bloquear",
        ["loginctl", "lock-session"],
        "Bloqueando.",
    ),
]
_TIME = re.compile(r"(?:que hora es|dime la hora)")
_DATE = re.compile(r"(?:que dia es(?: hoy)?|que fecha es(?: hoy)?|a que estamos(?: hoy)?)")
_OPEN = re.compile(r"abre (?:el |la |los |las )?(.+)")
_POWER = {
    re.compile(rf"apaga {_PC}"): ("apagar", "poweroff", "Apagando."),
    re.compile(rf"reinicia {_PC}"): ("reiniciar", "reboot", "Reiniciando."),
}
_COMPILED = [(re.compile(p), name, argv, say) for p, name, argv, say in _TABLE]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = " ".join(re.sub(r"[^a-z0-9%]+", " ", text).split())
    text = re.sub(r"^(?:por favor )+|(?: por favor)+$", "", text)
    return text.replace("%", " por ciento").strip()


def _clamp(value: str, low: int) -> int:
    return max(low, min(100, int(value)))


def make_handler(
    apps: dict[str, str],
    run: Callable[..., Any] = subprocess.run,
    launch: Callable[[list[str]], Any] | None = None,
    which: Callable[[str], str | None] = shutil.which,
    platform: str = sys.platform,
    now: Callable[[], datetime] = datetime.now,
) -> Callable[[str], str | Pending | None]:
    """A function that answers a quick command, or returns None to hand it to the model."""
    launch = launch or _launch
    known = {normalize(name): (name, target) for name, target in apps.items()}

    def execute(argv: list[str]) -> str | None:
        """Run a fixed argv; None when it went well, else what to tell the user."""
        program = which(argv[0])
        if program is None:
            return f"Me falta {argv[0]}: instala el paquete {_PACKAGES.get(argv[0], argv[0])}."
        try:
            done = run([program, *argv[1:]], check=False, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return f"No he podido: {argv[0]} ha fallado."
        if done.returncode == 0:
            return None
        if argv[0] == "playerctl":
            return "No hay ningún reproductor abierto."
        return f"No he podido: {argv[0]} ha fallado."

    def handle(text: str) -> str | Pending | None:
        said = normalize(text)
        if not said:
            return None
        if _TIME.fullmatch(said):
            t = now()
            return f"Son las {t.hour}:{t.minute:02d}."
        if _DATE.fullmatch(said):
            t = now()
            return f"Hoy es {_DAYS[t.weekday()]}, {t.day} de {_MONTHS[t.month - 1]} de {t.year}."
        for pattern, (verb, action, done_say) in _POWER.items():
            if pattern.fullmatch(said):
                if platform != "linux":
                    return _ONLY_LINUX

                def power(action: str = action, done_say: str = done_say) -> str:
                    return execute(["systemctl", action]) or done_say

                return Pending(say=f"Voy a {verb} el equipo. ¿Lo hago?", run=power)
        if m := _OPEN.fullmatch(said):
            app = known.get(m[1])
            if app is None:
                return None  # not in the user's list: the model answers
            if platform != "linux":
                return _ONLY_LINUX
            name, target = app
            if target.endswith(".desktop"):
                program, argv = which("gtk-launch"), [target.removesuffix(".desktop")]
                missing = "Me falta gtk-launch: instala el paquete gtk3."
            else:
                program, argv = which(target), []
                missing = f"No encuentro el programa {target} de «{name}»."
            if program is None:
                return missing
            try:
                launch([program, *argv])
            except OSError:
                return f"No he podido abrir {name}."
            return f"Abriendo {name}."
        for pattern, _name, argv, say in _COMPILED:
            m = pattern.fullmatch(said)
            if m is None:
                continue
            if platform != "linux":
                return _ONLY_LINUX
            if callable(argv):
                level = _clamp(m[1], 5 if "brightnessctl" in argv("0") else 0)
                problem = execute(argv(level))
                return problem or say(level)
            return execute(argv) or say
        return None

    return handle


def _launch(argv: list[str]) -> None:
    """Start an app detached from Savia: closing Savia does not close it."""
    subprocess.Popen(  # nosec B603
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
