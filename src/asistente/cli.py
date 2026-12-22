# SPDX-License-Identifier: GPL-3.0-or-later
"""Console front end: read a line, ask the agent, print the answer."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from asistente import __version__, models
from asistente.actionlog import ActionLog
from asistente.agent import Agent
from asistente.config import Config, ConfigError, get_api_key, load_config
from asistente.confirm import Confirmer
from asistente.enroll import run_enroll
from asistente.listen import run_listen
from asistente.llm import ChatClient
from asistente.memoria import Store as MemoryStore
from asistente.memoria import context as memory_context
from asistente.memoria import make_tools as memory_tools
from asistente.models import ModelError
from asistente.paths import data_dir
from asistente.rapidas import make_handler
from asistente.server import LocalServer, ModelMissingError, ServerError
from asistente.tools import Registry, abrir_web, hora, recordatorios, tiempo
from asistente.ventana import abrir, rms_to_level
from asistente.voice_cli import (
    PROFILE_FILE,
    VoiceDeps,
    ask_yes,
    build_enroll_deps,
    build_voice_deps,
    run_voice,
)

_EXIT_WORDS = {"salir", "adios", "adiós"}


class ChatLike(Protocol):
    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]: ...


def main(
    argv: list[str] | None = None,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
    client: ChatLike | None = None,
    voice_deps: VoiceDeps | None = None,
    server: Any = None,
    abrir_ventana: Callable[..., Any] = abrir,
) -> int:
    parser = argparse.ArgumentParser(
        prog="naranjos-asistente",
        description="Savia, asistente de voz local: texto por defecto, voz con --voz o --escucha.",
    )
    parser.add_argument(
        "--version", action="version", version=f"Savia {__version__} (naranjos-asistente)"
    )
    parser.add_argument("--config", type=Path, help="ruta de config.toml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--voz", action="store_true", help="hablar con el micrófono (Enter)")
    mode.add_argument(
        "--escucha",
        action="store_true",
        help="manos libres: despierta con la palabra de activación",
    )
    mode.add_argument(
        "--alta-voz", action="store_true", help="registrar tu voz para confirmar acciones por voz"
    )
    parser.add_argument(
        "--sin-logo",
        action="store_true",
        help="no dibujar la hoja de Savia arriba de la ventana (ver [ventana] en config.toml)",
    )
    args = parser.parse_args(argv)

    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print_fn(str(exc))
        return 2

    if args.alta_voz:
        enroll_deps = build_enroll_deps(cfg, input_fn, print_fn)
        if enroll_deps is None:
            return 2
        mic, embedder = enroll_deps
        return run_enroll(mic, embedder, data_dir() / PROFILE_FILE, input_fn, print_fn)

    if client is None:
        api_key = None
        if cfg.backend == "openrouter":
            api_key = get_api_key()
            if api_key is None:
                print_fn(
                    "Falta la clave de OpenRouter. Guárdala en el llavero del sistema: "
                    "keyring set asistente openrouter"
                )
                return 2
        client = ChatClient(cfg.base_url, cfg.model, api_key)
        if server is None:
            server = make_server(cfg)

    try:
        if server is not None:
            print_fn("Comprobando el modelo local…")
            try:
                started = _start_server(server, cfg, input_fn, print_fn)
            except KeyboardInterrupt:
                print_fn("Cancelado.")
                return 0
            if started is None:
                return 2
            if not started:
                print_fn("Uso el servidor del modelo que ya estaba en marcha.")
        mode = "escucha" if args.escucha else "voz" if args.voz else "texto"
        window = abrir_ventana(
            hoja=cfg.ventana.hoja,
            animacion=cfg.ventana.animacion,
            sin_logo=args.sin_logo,
            print_fn=print_fn,
        )
        try:
            with window:  # restores the terminal before the goodbye below
                return _run(cfg, mode, client, input_fn, window, voice_deps)
        except KeyboardInterrupt:  # Ctrl+C while thinking, listening or speaking
            print_fn("Hasta luego.")
            return 0
    finally:
        if server is not None:
            server.stop()


def _start_server(
    server: Any, cfg: Config, input_fn: Callable[[str], str], print_fn: Callable[[str], None]
) -> bool | None:
    """Start the server, offering to download the default model first. None on failure."""
    try:
        return server.ensure_running()
    except ModelMissingError as exc:
        models_dir = data_dir() / "models"
        if cfg.servidor.model_path != models.llm_path(models_dir):
            print_fn(str(exc))
            return None
    except ServerError as exc:
        print_fn(str(exc))
        return None
    warning = models.ram_warning(models_dir)
    if warning:
        print_fn(warning)
    print_fn("Me falta el modelo de lenguaje. " + models.describe_download("llm", ""))
    if not ask_yes(input_fn):
        print_fn("Sin el modelo no puedo contestar. Vuelve a abrirme cuando quieras bajarlo.")
        return None
    try:
        models.ensure_llm(models_dir, progress=_progress_printer(print_fn))
    except ModelError as exc:
        print_fn(str(exc))
        print_fn("Si vuelves a abrirme, la descarga continuará donde se quedó.")
        return None
    except KeyboardInterrupt:
        print_fn("Descarga pausada: si vuelves a abrirme, continuará donde se quedó.")
        raise
    try:
        return server.ensure_running()
    except ServerError as exc:
        print_fn(str(exc))
        return None


def _progress_printer(print_fn: Callable[[str], None]) -> Callable[[int, int], None]:
    """Print the download progress every 5 %."""
    shown = [-1]

    def report(done: int, total: int) -> None:
        pct = min(100, done * 100 // max(total, 1))
        if pct // 5 > shown[0]:
            shown[0] = pct // 5
            print_fn(f"Descargando el modelo… {pct} %")

    return report


def make_server(cfg: Config) -> LocalServer | None:
    """The local server to start, or None if the user runs it some other way."""
    s = cfg.servidor
    if cfg.backend != "local" or not s.autostart or s.model_path is None:
        return None
    return LocalServer(s, cfg.base_url, log_path=data_dir() / "llama-server.log")


def _run(
    cfg: Config,
    mode: str,
    client: ChatLike,
    input_fn: Callable[[str], str],
    window: Any,
    voice_deps: VoiceDeps | None,
) -> int:
    print_fn = window.print
    registry = Registry()
    registry.register(hora.TOOL)
    registry.register(tiempo.make_tool())
    registry.register(abrir_web.make_tool(cfg.sites))
    reminders = recordatorios.Store(data_dir() / "recordatorios.db")
    scheduler = recordatorios.SystemdScheduler()
    recordatorios.resync(reminders, scheduler, datetime.now())
    for tool in recordatorios.make_tools(reminders, scheduler):
        registry.register(tool)
    notifier = recordatorios.Avisador(reminders, print_fn)
    notifier.start()
    try:
        return _converse(cfg, mode, client, input_fn, window, voice_deps, registry)
    finally:
        notifier.stop()


def _converse(
    cfg: Config,
    mode: str,
    client: ChatLike,
    input_fn: Callable[[str], str],
    window: Any,
    voice_deps: VoiceDeps | None,
    registry: Registry,
) -> int:
    print_fn = window.print
    memory = MemoryStore(data_dir() / "memoria.db")
    agent = Agent(
        client,
        registry,
        Confirmer(),
        ActionLog(data_dir() / "actions.db"),
        require_voice=mode != "texto",  # by voice, effects also need the owner's voice
        quick=make_handler(cfg.apps),
        context=lambda: memory_context(memory),
    )
    for tool in memory_tools(memory, heard=lambda: agent.user_text):
        registry.register(tool)

    if mode != "texto":
        listening = mode == "escucha"
        deps = voice_deps or build_voice_deps(
            cfg,
            input_fn,
            print_fn,
            listening=listening,
            on_level=lambda rms: window.nivel(rms_to_level(rms)),
        )
        if deps is None:
            return 2
        if listening:
            return run_listen(
                agent,
                deps.audio_in,
                deps.transcriber,
                deps.voice,
                deps.audio_out,
                cfg.voz.wake_phrases,
                print_fn,
                speaker=deps.speaker,
                ventana=window,
            )
        return run_voice(
            agent,
            deps.audio_in,
            deps.transcriber,
            deps.voice,
            deps.audio_out,
            input_fn,
            print_fn,
            speaker=deps.speaker,
            ventana=window,
        )

    print_fn("Savia lista. Escribe «salir» para terminar.")
    while True:
        window.estado("reposo", quieto=True)  # never redraw under what you type
        try:
            text = input_fn("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text.lower() in _EXIT_WORDS:
            break
        window.estado("pensando")
        answer = agent.reply(text)
        window.estado("reposo", quieto=True)  # no "hablando" in text mode
        print_fn(answer)
    return 0
