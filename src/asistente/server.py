# SPDX-License-Identifier: GPL-3.0-or-later
"""Start and stop the local model server (llama.cpp's llama-server) when the user wants it.

Only a server on 127.0.0.1 is ever started, with an argument list (no shell). A server that
was already running is reused and never stopped by us.
"""

from __future__ import annotations

import os
import shutil
import subprocess  # nosec B404

# Only the llama-server binary is run, with an argument list and no shell.
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

_LOCAL_HOSTS = {"127.0.0.1", "localhost"}


_LLAMA_RELEASES = "https://github.com/ggml-org/llama.cpp/releases"


def llama_hint(platform: str) -> str:
    """How to get llama-server on this system."""
    tail = " O, si ya lo tienes, pon su ruta en [servidor] binary del config.toml."
    if platform == "win32":
        return (
            f"Baja el .zip de Windows de {_LLAMA_RELEASES}, descomprímelo y pon la ruta de "
            "llama-server.exe en [servidor] binary del config.toml (en %APPDATA%\\asistente)."
        )
    if platform == "darwin":
        return (
            f"Instálalo con Homebrew: brew install llama.cpp (o bájalo de {_LLAMA_RELEASES})."
            + tail
        )
    return (
        "Instala llama.cpp con el gestor de paquetes de tu distribución (en NaranjOS ya viene) "
        f"o baja llama-server de {_LLAMA_RELEASES}." + tail
    )


class ServerError(Exception):
    """The local server could not be started; the message tells the user what to do."""


class ModelMissingError(ServerError):
    """The model file to load is not there (it may still need to be downloaded)."""


@dataclass(frozen=True)
class ServerSettings:
    binary: str = "llama-server"
    model_path: Path | None = None
    threads: int = max(1, (os.cpu_count() or 2) // 2)
    context: int = 8192
    autostart: bool = True


def _health_ok(url: str) -> bool:
    try:
        return httpx.get(url, timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


class LocalServer:
    def __init__(
        self,
        settings: ServerSettings,
        base_url: str,
        log_path: Path,
        popen: Callable[..., Any] = subprocess.Popen,
        probe: Callable[[str], bool] = _health_ok,
        which: Callable[[str], str | None] = shutil.which,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        startup_timeout: float = 180.0,
    ) -> None:
        self._s = settings
        parts = urlsplit(base_url)
        self._host = parts.hostname or ""
        self._port = parts.port or 80
        self._health = f"http://127.0.0.1:{self._port}/health"
        self._log_path = log_path
        self._popen, self._probe, self._which = popen, probe, which
        self._sleep, self._clock, self._timeout = sleep, clock, startup_timeout
        self._proc: Any = None
        self._log: Any = None

    def ensure_running(self) -> bool:
        """Start the server unless one already answers. True if we started it."""
        if self._host not in _LOCAL_HOSTS:
            raise ServerError("Solo arranco el servidor del modelo en 127.0.0.1.")
        if self._probe(self._health):
            return False
        binary = self._which(self._s.binary)
        if not binary:
            raise ServerError(f"No encuentro {self._s.binary}. {llama_hint(sys.platform)}")
        model = self._s.model_path
        if model is None or not Path(model).is_file():
            raise ModelMissingError(
                f"No encuentro el modelo {model}. Revisa [servidor] model_path en config.toml."
            )
        cmd = [
            binary,
            "-m",
            str(model),
            "--host",
            "127.0.0.1",
            "--port",
            str(self._port),
            "--jinja",
            "-c",
            str(self._s.context),
            "-t",
            str(self._s.threads),
            "--no-webui",
        ]
        self._log = open(self._log_path, "ab")  # noqa: SIM115 - kept open while the server runs
        try:
            self._proc = self._popen(cmd, stdout=self._log, stderr=subprocess.STDOUT)
        except OSError as exc:
            self._close_log()
            raise ServerError(
                f"{binary} no se puede ejecutar ({exc.strerror or exc}). "
                "¿Es el llama-server de tu sistema y procesador?"
            ) from None
        try:
            return self._wait_until_ready()
        except KeyboardInterrupt:
            self.stop()
            raise

    def _wait_until_ready(self) -> bool:
        deadline = self._clock() + self._timeout
        while self._clock() < deadline:
            if self._proc.poll() is not None:
                self._close_log()
                self._proc = None
                raise ServerError(
                    f"El servidor del modelo se cerró al arrancar. Mira {self._log_path}."
                )
            if self._probe(self._health):
                return True
            self._sleep(1.0)
        self.stop()
        raise ServerError("El servidor del modelo tarda demasiado en arrancar; lo he parado.")

    def stop(self) -> None:
        """Stop the server only if we started it."""
        proc, self._proc = self._proc, None
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self._close_log()

    def _close_log(self) -> None:
        if self._log is not None:
            self._log.close()
            self._log = None
