# SPDX-License-Identifier: GPL-3.0-or-later
"""Open a website. Known aliases open directly; any other https URL needs confirmation.

The URL shown in the confirmation is built by code from the validated value, never from
text the model wrote about it.
"""

from __future__ import annotations

import os
import re
import shutil

# Only xdg-open is run, with an argument list and no shell.
import subprocess  # nosec B404
import sys
import unicodedata
import webbrowser
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from asistente.confirm import Pending
from asistente.tools import Tool
from asistente.wake import edit_distance

_MAX_URL = 200
# xdg-open fails within a fraction of a second when there is no browser; when it starts one it may
# stay alive until the browser detaches, so a launcher still running after this counts as opened.
_LAUNCH_WAIT = 1.5
_NOT_OPENED = "No he podido abrir el navegador."
# A bare ASCII domain such as "example.org" or "www.example.org/pagina": what people say aloud.
_BARE_DOMAIN = re.compile(
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}(?:/[^\s@]*)?"
)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _near_alias(aliases: dict[str, str], name: str) -> str | None:
    """A listed site whose name is one letter off ("canpus" for "campus"), if exactly one is."""
    if len(name) < 4:
        return None
    near = {url for alias, url in aliases.items() if edit_distance(alias, name) <= 1}
    return near.pop() if len(near) == 1 else None


def _as_url(target: str) -> str:
    """Add https:// to a bare domain; anything else is returned unchanged (and validated later)."""
    candidate = target.strip().rstrip(".,;:!?")
    return f"https://{candidate}" if _BARE_DOMAIN.fullmatch(candidate) else target


def validate_url(url: str) -> str | None:
    """Return the URL if it is a plain https URL with a host and no credentials."""
    url = url.strip()
    if not url or len(url) > _MAX_URL or re.search(r"[\s\x00-\x1f\x7f]", url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        has_userinfo = parts.username is not None or parts.password is not None
        parts.port  # noqa: B018 - raises ValueError on an invalid port
    except ValueError:
        return None
    if parts.scheme != "https" or not host or has_userinfo or "@" in parts.netloc:
        return None
    return url


def open_url(
    url: str,
    popen: Callable[..., Any] = subprocess.Popen,
    which: Callable[[str], str | None] = shutil.which,
    fallback: Callable[[str], bool] = webbrowser.open,
    platform: str = sys.platform,
    startfile: Callable[[str], Any] | None = None,
) -> bool:
    """Open a validated https URL and say whether the launcher worked.

    Windows: the system's handler for https (os.startfile), which raises if it fails.
    Linux: webbrowser.open guesses from "is the process still alive", which is a race with
    xdg-open, so we run xdg-open ourselves and read its exit code instead.
    """
    if platform == "win32":
        try:
            (startfile or os.startfile)(url)  # type: ignore[attr-defined]  # Windows only
        except OSError:
            return False
        return True
    if not which("xdg-open"):
        return fallback(url)
    try:
        proc = popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return proc.wait(timeout=_LAUNCH_WAIT) == 0
    except subprocess.TimeoutExpired:
        return True  # still starting the browser: it is opening
    except OSError:
        return False


def make_tool(sites: dict[str, str], opener: Callable[[str], bool] = open_url) -> Tool:
    aliases = {_norm(name): url for name, url in sites.items()}

    def run(args: dict[str, Any]) -> str | Pending:
        target = str(args.get("destino") or "").strip()
        if not target:
            return "Dime qué web quieres abrir."
        alias_url = aliases.get(_norm(target)) or _near_alias(aliases, _norm(target))
        if alias_url is not None:
            return f"Abriendo {target.strip()}." if opener(alias_url) else _NOT_OPENED
        url = validate_url(_as_url(target))
        if url is None:
            return "No puedo abrir eso: solo abro webs de mi lista o direcciones https válidas."

        def do_open() -> str:
            return "Abierto." if opener(url) else _NOT_OPENED

        return Pending(say=f"Voy a abrir {url}. ¿Lo hago?", run=do_open)

    description = (
        "Abre una web en el navegador. 'destino' es el nombre de un sitio conocido, "
        "una dirección https o un dominio como example.org."
    )
    if sites:
        # Lets the model map a misheard name ("canpus") to one of the user's sites.
        description += " Webs de la lista: " + ", ".join(list(sites)[:30]) + "."
    return Tool(
        name="abrir_web",
        description=description,
        parameters={
            "type": "object",
            "properties": {"destino": {"type": "string"}},
            "required": ["destino"],
        },
        run=run,
    )
