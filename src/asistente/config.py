# SPDX-License-Identifier: GPL-3.0-or-later
"""User configuration (config.toml) and the API key lookup (system keyring).

Without a config.toml everything has a default: the local llama-server running Gemma 4 E4B from
the user's data folder.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import keyring
import keyring.errors

from asistente.models import DEFAULT_VOICE, LLM_NAME, VOICES, llm_path
from asistente.paths import data_dir
from asistente.server import ServerSettings
from asistente.tools.abrir_web import validate_url
from asistente.wake import DEFAULT_WAKES, comparable

KEYRING_SERVICE = "asistente"
_BASE_URLS = {
    "local": "http://127.0.0.1:8080/v1",  # llama-server (llama.cpp)
    "ollama": "http://127.0.0.1:11434/v1",  # alias of "local" that keeps Ollama's port
    "openrouter": "https://openrouter.ai/api/v1",
}


class ConfigError(Exception):
    """The configuration is missing or invalid; the message tells the user what to do."""


_STT_MODELS = ("tiny", "base", "small")


_APP = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,99}")  # one word: no spaces, slashes or ;


@dataclass(frozen=True)
class VozConfig:
    stt_model: str = "small"
    voice: str = DEFAULT_VOICE
    input_device: int | str | None = None
    output_device: int | str | None = None
    silence_seconds: float = 1.5
    wake_phrases: tuple[str, ...] = DEFAULT_WAKES
    owner_threshold: float = 0.5


@dataclass(frozen=True)
class VentanaConfig:
    hoja: bool = True  # draw Savia's leaf at the top of the window
    animacion: bool = True  # animate it; false draws a still image of each state


@dataclass(frozen=True)
class Config:
    backend: Literal["local", "openrouter"]
    model: str
    base_url: str
    sites: dict[str, str] = field(default_factory=dict)
    apps: dict[str, str] = field(default_factory=dict)  # «abre <nombre>»: .desktop id or program
    voz: VozConfig = field(default_factory=VozConfig)
    servidor: ServerSettings = field(default_factory=ServerSettings)
    ventana: VentanaConfig = field(default_factory=VentanaConfig)


def load_config(path: Path | None = None) -> Config:
    """Read config.toml; the default one may be missing, a path given explicitly may not."""
    explicit = path is not None
    path = path or data_dir() / "config.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if explicit:
            raise ConfigError(
                f"No encuentro {path} (el config.toml que me has indicado)."
            ) from None
        data = {}
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"No puedo leer {path}: {exc}") from None

    backend = data.get("backend", "local")
    if backend not in _BASE_URLS:
        raise ConfigError('backend debe ser "local" u "openrouter"')
    model = data.get("model", LLM_NAME if backend in ("local", "ollama") else None)
    if not isinstance(model, str) or not model.strip():
        raise ConfigError(f'Falta "model" en {path} (el nombre del modelo a usar).')
    base_url = data.get("base_url", _BASE_URLS[backend])
    if not isinstance(base_url, str) or not base_url:
        raise ConfigError("base_url debe ser un texto")
    sites = data.get("sites", {})
    if not isinstance(sites, dict):
        raise ConfigError("[sites] debe ser una tabla de nombre = url")
    for name, url in sites.items():
        if not isinstance(url, str) or validate_url(url) is None:
            raise ConfigError(f"La web «{name}» no es una URL https válida")
    apps = data.get("apps", {})
    if not isinstance(apps, dict):
        raise ConfigError("[apps] debe ser una tabla de nombre = programa")
    for name, target in apps.items():
        if not isinstance(target, str) or not _APP.fullmatch(target):
            raise ConfigError(
                f"La app «{name}» debe ser un .desktop (firefox.desktop) o el nombre de un "
                "programa, sin argumentos ni rutas"
            )
    return Config(
        backend="local" if backend == "ollama" else backend,
        model=model.strip(),
        base_url=base_url.rstrip("/"),
        sites=sites,
        apps=apps,
        voz=_load_voz(data.get("voz", {})),
        servidor=_load_servidor(data.get("servidor", {})),
        ventana=_load_ventana(data.get("ventana", {})),
    )


def _load_ventana(table: object) -> VentanaConfig:
    if not isinstance(table, dict):
        raise ConfigError("[ventana] debe ser una tabla")
    values = {}
    for key in ("hoja", "animacion"):
        value = table.get(key, True)
        if not isinstance(value, bool):
            raise ConfigError(f"[ventana] {key} debe ser true o false")
        values[key] = value
    return VentanaConfig(**values)


def _device(table: dict, key: str) -> int | str | None:
    value = table.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ConfigError(f"[voz] {key} debe ser un número o un texto")
    return value


def _silence_seconds(table: dict) -> float:
    value = table.get("silence_seconds", 1.5)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError("[voz] silence_seconds debe ser un número")
    if not 0.5 <= value <= 5.0:
        raise ConfigError("[voz] silence_seconds debe estar entre 0.5 y 5 segundos")
    return value


def _load_servidor(table: object) -> ServerSettings:
    if not isinstance(table, dict):
        raise ConfigError("[servidor] debe ser una tabla")
    base = ServerSettings()
    binary = table.get("binary", base.binary)
    if not isinstance(binary, str) or not binary.strip():
        raise ConfigError("[servidor] binary debe ser un texto (ruta o nombre de llama-server)")
    model_path = table.get("model_path")
    if model_path is not None and (not isinstance(model_path, str) or not model_path.strip()):
        raise ConfigError("[servidor] model_path debe ser un texto (ruta del .gguf)")
    threads = table.get("threads", base.threads)
    if isinstance(threads, bool) or not isinstance(threads, int) or threads < 1:
        raise ConfigError("[servidor] threads debe ser un número entero mayor que 0")
    context = table.get("context", base.context)
    if isinstance(context, bool) or not isinstance(context, int) or context < 512:
        raise ConfigError("[servidor] context debe ser un número entero de 512 o más")
    autostart = table.get("autostart", True)
    if not isinstance(autostart, bool):
        raise ConfigError("[servidor] autostart debe ser true o false")
    return ServerSettings(
        binary=binary.strip(),
        model_path=Path(model_path).expanduser() if model_path else llm_path(data_dir() / "models"),
        threads=threads,
        context=context,
        autostart=autostart,
    )


def _load_voz(table: object) -> VozConfig:
    if not isinstance(table, dict):
        raise ConfigError("[voz] debe ser una tabla")
    stt_model = table.get("stt_model", "small")
    if stt_model not in _STT_MODELS:
        raise ConfigError(f"[voz] stt_model debe ser uno de: {', '.join(_STT_MODELS)}")
    voice = table.get("voice", DEFAULT_VOICE)
    if voice not in VOICES:
        raise ConfigError(f"[voz] voice desconocida; opciones: {', '.join(VOICES)}")
    return VozConfig(
        stt_model=stt_model,
        voice=voice,
        input_device=_device(table, "input_device"),
        output_device=_device(table, "output_device"),
        silence_seconds=_silence_seconds(table),
        wake_phrases=_wake_phrases(table),
        owner_threshold=_owner_threshold(table),
    )


def _owner_threshold(table: dict) -> float:
    value = table.get("umbral_dueno", 0.5)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1:
        raise ConfigError("[voz] umbral_dueno debe ser un número entre 0 y 1 (por ejemplo 0.5)")
    return float(value)


def _wake_phrases(table: dict) -> tuple[str, ...]:
    """The phrases that wake the assistant: one, a list, or (if absent) the Savia defaults."""
    if "palabra_activacion" not in table:
        return DEFAULT_WAKES
    value = table["palabra_activacion"]
    values = value if isinstance(value, list) else [value]
    phrases = tuple(_wake_phrase(v) for v in values)
    if not phrases:
        raise ConfigError("[voz] palabra_activacion no puede ser una lista vacía")
    return phrases


def _wake_phrase(value: object) -> str:
    phrase = " ".join(value.lower().split()) if isinstance(value, str) else ""
    if (
        not (2 <= len(phrase) <= 40)
        or not all(ch.isalpha() or ch == " " for ch in phrase)
        or len(comparable(phrase)) < 2
    ):
        raise ConfigError("[voz] palabra_activacion debe tener de 2 a 40 letras (y espacios)")
    return phrase


def get_api_key(name: str = "openrouter") -> str | None:
    """API key from the system keyring, or None if absent or no keyring is available."""
    try:
        return keyring.get_password(KEYRING_SERVICE, name)
    except keyring.errors.KeyringError:
        return None
