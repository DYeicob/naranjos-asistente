# SPDX-License-Identifier: GPL-3.0-or-later
"""Hands-free loop: sleep until the wake phrase, then answer. Audio stays in memory only.

Low power: the microphone read blocks (no busy loop) and Whisper only runs when the energy
detector heard speech. While an action waits for confirmation, only a yes or no is accepted
(the wake phrase may come first): anything else cancels it without reaching the model, and two
silent spells in a row (about 10 s) cancel it too.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from asistente.audio import AudioError
from asistente.confirm import parse_answer
from asistente.stt import failure_message, log_failure
from asistente.ventana import NullVentana
from asistente.voice_cli import NOT_HEARD, owner_check, speak
from asistente.wake import ENGLISH_PREFIXES, split_any

_MAX_AUDIO_ERRORS = 3
_MAX_SILENCES_WHILE_WAITING = 2
_ASK = "¿Sí?"


def run_listen(
    agent: Any,
    audio_in: Any,
    transcriber: Any,
    voice: Any,
    audio_out: Any,
    phrases: Sequence[str],
    print_fn: Callable[[str], None] = print,
    speaker: Any = None,
    ventana: Any = None,
) -> int:
    loop = _Loop(agent, audio_in, transcriber, voice, audio_out, phrases, print_fn, speaker)
    loop.ventana = ventana or loop.ventana
    try:
        return loop.run()
    except KeyboardInterrupt:
        return 0


class _Loop:
    def __init__(
        self,
        agent: Any,
        audio_in: Any,
        transcriber: Any,
        voice: Any,
        audio_out: Any,
        phrases: Sequence[str],
        print_fn: Callable[[str], None],
        speaker: Any,
    ) -> None:
        self.agent, self.audio_in, self.transcriber = agent, audio_in, transcriber
        self.voice, self.audio_out, self.phrases = voice, audio_out, tuple(phrases)
        self.print, self.speaker = print_fn, speaker
        # Whisper runs in Spanish; English phrases need a second, English pass on the same audio.
        self.english = any(p.startswith(ENGLISH_PREFIXES) for p in self.phrases)
        first = self.phrases[0].capitalize().replace("savia", "Savia") if self.phrases else ""
        self.sleeping = f"[durmiendo] Di «{first}» para hablarme. Ctrl+C para salir."
        self.errors = 0
        self.silences = 0
        self.ventana: Any = NullVentana()

    def run(self) -> int:
        self.print(self.sleeping)
        self.ventana.estado("reposo")
        while True:
            try:
                heard, audio = self._hear()
            except AudioError as exc:
                if self._audio_failed(exc):
                    return 2
                continue
            if self.agent.awaiting_confirmation:
                self._answer_pending(heard, audio)
                continue
            if not heard:
                continue
            command = split_any(heard, self.phrases)
            if command is None:
                command = self._english_wake(audio)
            if command is None:
                continue
            if not command:
                command, audio = self._ask_for_command()
                if not command:
                    continue
            self._reply(command, audio)

    def _answer_pending(self, heard: str, audio: Any) -> None:
        if not heard:
            self.silences += 1
            if self.silences >= _MAX_SILENCES_WHILE_WAITING:
                self._cancel("No me has contestado; lo cancelo.")
            return
        self.silences = 0
        answer = split_any(heard, self.phrases) or heard
        if parse_answer(answer) == "other":
            self.print(f"Tú: {heard}")
            self._cancel("Cancelado.")
            return
        self._reply(answer, audio)

    def _english_wake(self, audio: Any) -> str | None:
        """The command after an English wake phrase, from an English pass, or None."""
        if not self.english:
            return None
        try:
            heard = str(self.transcriber.transcribe(audio, language="en")).strip()
        except Exception:  # noqa: BLE001 - a model failure must not end the session
            log_failure("transcribir en inglés (--escucha)")
            return None
        return split_any(heard, self.phrases)

    def _ask_for_command(self) -> tuple[str, Any]:
        self.print("Te escucho…")
        speak(self.voice, self.audio_out, _ASK, self.print, self.ventana)
        self.ventana.estado("escuchando")
        try:
            command, audio = self._hear()
        except AudioError as exc:
            self._audio_failed(exc)
            command, audio = "", None
        if not command:
            self.print(NOT_HEARD)
            self.print(self.sleeping)
            self.ventana.estado("reposo")
        return command, audio

    def _reply(self, command: str, audio: Any) -> None:
        self.print(f"Tú: {command}")
        self.print("[pensando]")
        self.ventana.estado("pensando")
        answer = self.agent.reply(command, voice_ok=owner_check(self.speaker, audio))
        self.print(answer)
        speak(self.voice, self.audio_out, answer, self.print, self.ventana)
        self.silences = 0
        if self.agent.awaiting_confirmation:
            self.ventana.estado("escuchando")  # waiting for a yes or no
        else:
            self.print(self.sleeping)
            self.ventana.estado("reposo")

    def _cancel(self, message: str) -> None:
        self.agent.cancel_pending()
        self.silences = 0
        self.print(message)
        speak(self.voice, self.audio_out, message, self.print, self.ventana)
        self.print(self.sleeping)
        self.ventana.estado("reposo")

    def _audio_failed(self, exc: AudioError) -> bool:
        """Report an audio error; True when they keep happening and the loop should stop."""
        self.errors += 1
        self.print(str(exc))
        return self.errors >= _MAX_AUDIO_ERRORS

    def _hear(self) -> tuple[str, Any]:
        """One utterance as (text, audio); text is '' for silence or a failed transcription."""
        audio = self.audio_in.record_utterance()
        self.errors = 0
        if audio is None:
            return "", None
        try:
            return str(self.transcriber.transcribe(audio)).strip(), audio
        except Exception:  # noqa: BLE001 - a model failure must not end the session
            self.print(failure_message("transcribir (--escucha)"))
            return "", audio
