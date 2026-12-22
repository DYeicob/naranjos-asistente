# SPDX-License-Identifier: GPL-3.0-or-later
"""Push-to-talk loop: Enter, speak, read the answer aloud. Audio stays in memory only."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from asistente import audio, models
from asistente.audio import AudioError, AudioIn, AudioOut, levels
from asistente.config import Config
from asistente.models import ModelError
from asistente.paths import data_dir
from asistente.speaker import Embedder, SpeakerCheck, SpeakerError, load_profile
from asistente.stt import Transcriber, failure_message
from asistente.tts import TTSError, Voice
from asistente.ventana import NullVentana

_QUIT = {"q", "salir"}
_YES = {"s", "si", "sí", "y", "yes"}
NOT_HEARD = "No te he oído."
LEVEL_STEP = 0.03  # seconds per level of the spoken answer


def ask_yes(input_fn: Callable[[str], str], prompt: str = "¿Descargo? (s/n): ") -> bool:
    """True only for a clear yes; Ctrl+C or end of input count as no."""
    try:
        answer = input_fn(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in _YES


PROFILE_FILE = "voz-dueno.npy"


def run_voice(
    agent: Any,
    audio_in: Any,
    transcriber: Any,
    voice: Any,
    audio_out: Any,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
    speaker: Any = None,
    ventana: Any = None,
) -> int:
    ventana = ventana or NullVentana()
    while True:
        ventana.estado("reposo")
        try:
            key = input_fn("Enter para hablar, q para salir: ")
        except (EOFError, KeyboardInterrupt):
            return 0
        if key.strip().lower() in _QUIT:
            return 0

        print_fn("Escuchando…")
        ventana.estado("escuchando")
        try:
            audio = audio_in.record_utterance()
        except AudioError as exc:
            print_fn(str(exc))
            continue
        if audio is None:
            print_fn(NOT_HEARD)
            continue

        ventana.estado("pensando")
        try:
            text = transcriber.transcribe(audio)
        except Exception:  # noqa: BLE001 - a model failure must not end the session
            print_fn(failure_message("transcribir (--voz)"))
            continue
        if not text.strip():
            print_fn(NOT_HEARD)
            continue

        print_fn(f"Tú: {text}")
        answer = agent.reply(text, voice_ok=owner_check(speaker, audio))
        print_fn(answer)
        speak(voice, audio_out, answer, print_fn, ventana)


def owner_check(speaker: Any, audio: Any) -> bool | None:
    """Whether the owner spoke this audio; None if no voice profile is set up."""
    if speaker is None:
        return None
    try:
        return bool(speaker.is_owner(audio))
    except SpeakerError:
        return None  # unusable voice print: the agent asks for a new enrolment


def speak(
    voice: Any,
    audio_out: Any,
    text: str,
    print_fn: Callable[[str], None],
    ventana: Any = None,
) -> None:
    """Say ``text``; the leaf (if any) shows "hablando" with the level of the voice."""
    try:
        audio, rate = voice.synthesize(text)
        if len(audio):
            if ventana is not None:
                ventana.voz(levels(audio, rate, LEVEL_STEP), LEVEL_STEP)
                ventana.estado("hablando")
            audio_out.play(audio, rate)
    except (TTSError, AudioError) as exc:
        print_fn(str(exc))


@dataclass
class VoiceDeps:
    audio_in: Any
    transcriber: Any
    voice: Any
    audio_out: Any
    speaker: Any = None


def build_voice_deps(
    cfg: Config,
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
    listening: bool = False,
    on_level: Callable[[float], None] | None = None,
) -> VoiceDeps | None:
    """Check audio, ask before downloading models, and build the voice components."""
    try:
        audio.ensure_available()
    except AudioError as exc:
        print_fn(str(exc))
        return None

    models_dir = data_dir() / "models"
    stt_name, voice_name = cfg.voz.stt_model, cfg.voz.voice
    missing = []
    if not models.whisper_ready(stt_name, models_dir):
        missing.append(models.describe_download("whisper", stt_name))
    if not models.voice_ready(voice_name, models_dir):
        missing.append(models.describe_download("voice", voice_name))
    if missing:
        warning = models.ram_warning(models_dir)
        if warning:
            missing.insert(0, warning)
        for line in missing:
            print_fn(line)
        if not ask_yes(input_fn):
            print_fn("Sin esos modelos no puedo usar la voz.")
            return None

    try:
        whisper_path = models.ensure_whisper(stt_name, models_dir)
        voice_path = models.ensure_voice(voice_name, models_dir)
    except ModelError as exc:
        print_fn(str(exc))
        return None
    return VoiceDeps(
        audio_in=AudioIn(
            device=cfg.voz.input_device,
            silence_seconds=cfg.voz.silence_seconds,
            on_ready=None if listening else (lambda: print_fn("Ya puedes hablar.")),
            on_level=on_level,
        ),
        transcriber=Transcriber(
            whisper_path,
            hint_words=(list(cfg.voz.wake_phrases) if listening else []) + list(cfg.sites),
        ),
        voice=Voice(voice_path),
        audio_out=AudioOut(device=cfg.voz.output_device),
        speaker=build_speaker(cfg, models_dir, print_fn),
    )


def build_speaker(
    cfg: Config, models_dir: Path, print_fn: Callable[[str], None]
) -> SpeakerCheck | None:
    """The owner voice check, or None (then actions with effects are refused by voice)."""
    try:
        profile = load_profile(data_dir() / PROFILE_FILE)
    except SpeakerError as exc:
        print_fn(str(exc))
        return None
    if profile is None:
        print_fn(
            "Aún no conozco tu voz: por voz no haré acciones con efectos. "
            "Para darla de alta, arráncame con --alta-voz."
        )
        return None
    if not models.speaker_ready(models_dir):
        print_fn("Falta el modelo que reconoce tu voz. Vuelve a hacer el alta: --alta-voz")
        return None
    return SpeakerCheck(Embedder(models.speaker_path(models_dir)), profile, cfg.voz.owner_threshold)


def build_enroll_deps(
    cfg: Config, input_fn: Callable[[str], str], print_fn: Callable[[str], None]
) -> tuple[AudioIn, Embedder] | None:
    """Microphone and speaker model for the voice enrolment (asks before downloading)."""
    try:
        audio.ensure_available()
    except AudioError as exc:
        print_fn(str(exc))
        return None
    models_dir = data_dir() / "models"
    if not models.speaker_ready(models_dir):
        warning = models.ram_warning(models_dir)
        if warning:
            print_fn(warning)
        print_fn(models.describe_download("speaker", ""))
        if not ask_yes(input_fn):
            print_fn("Sin ese modelo no puedo reconocer tu voz.")
            return None
    try:
        model_path = models.ensure_speaker(models_dir)
    except ModelError as exc:
        print_fn(str(exc))
        return None
    mic = AudioIn(
        device=cfg.voz.input_device,
        silence_seconds=cfg.voz.silence_seconds,
        on_ready=lambda: print_fn("Ya puedes hablar."),
    )
    return mic, Embedder(model_path)
