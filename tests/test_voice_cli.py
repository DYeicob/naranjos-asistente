# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import json

import numpy as np
import pytest

from asistente.actionlog import ActionLog
from asistente.agent import Agent
from asistente.audio import AudioError
from asistente.confirm import Confirmer, Pending
from asistente.tools import Registry, Tool
from asistente.tts import TTSError
from asistente.voice_cli import run_voice

AUDIO = np.full(1600, 0.1, dtype=np.float32)


class Rig:
    """Doubles that share one event list so ordering can be asserted."""

    def __init__(self, heard=(), texts=(), answers=(), synth_error=None, play_error=None):
        self.events = []
        self._heard = iter(heard)
        self._texts = iter(texts)
        self._answers = iter(answers)
        self._synth_error = synth_error
        self._play_error = play_error
        self.out = []

    # AudioIn
    def record_utterance(self):
        self.events.append("record")
        item = next(self._heard)
        if isinstance(item, Exception):
            raise item
        return item

    # Transcriber
    def transcribe(self, audio):
        self.events.append("transcribe")
        return next(self._texts)

    # Agent
    def reply(self, text, voice_ok=None):
        self.events.append("reply")
        self.voice_ok = voice_ok
        return next(self._answers)

    # Voice
    def synthesize(self, text):
        self.events.append("synth")
        if self._synth_error:
            raise self._synth_error
        return np.ones(10, dtype=np.float32), 22050

    # AudioOut
    def play(self, audio, rate):
        self.events.append("play")
        if self._play_error:
            raise self._play_error

    def run(self, keys):
        feed = iter(keys)

        def input_fn(prompt=""):
            try:
                item = next(feed)
            except StopIteration:
                raise EOFError from None
            if isinstance(item, BaseException):
                raise item
            return item

        return run_voice(
            self,
            self,
            self,
            self,
            self,
            input_fn=input_fn,
            print_fn=self.out.append,
            speaker=getattr(self, "speaker", None),
        )


def test_full_turn_prints_and_speaks():
    rig = Rig(heard=[AUDIO], texts=["hola"], answers=["Buenas."])
    assert rig.run(["", "q"]) == 0
    assert rig.events == ["record", "transcribe", "reply", "synth", "play"]
    assert "Escuchando…" in rig.out
    assert "Tú: hola" in rig.out
    assert "Buenas." in rig.out


def test_nothing_heard_does_not_call_agent():
    rig = Rig(heard=[None])
    rig.run(["", "q"])
    assert "No te he oído." in rig.out
    assert "reply" not in rig.events


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_transcript_does_not_call_agent(text):
    rig = Rig(heard=[AUDIO], texts=[text])
    rig.run(["", "q"])
    assert "No te he oído." in rig.out
    assert "reply" not in rig.events


def test_does_not_record_while_speaking():
    rig = Rig(heard=[AUDIO, AUDIO], texts=["uno", "dos"], answers=["a", "b"])
    rig.run(["", "", "q"])
    turn = ["record", "transcribe", "reply", "synth", "play"]
    assert rig.events == turn + turn


def test_audio_error_is_reported_and_loop_continues():
    rig = Rig(
        heard=[AudioError("No puedo usar el micrófono."), AUDIO],
        texts=["hola"],
        answers=["Buenas."],
    )
    assert rig.run(["", "", "q"]) == 0
    assert "No puedo usar el micrófono." in rig.out
    assert "Buenas." in rig.out


def test_tts_error_still_shows_text():
    rig = Rig(heard=[AUDIO], texts=["hola"], answers=["Buenas."], synth_error=TTSError("sin voz"))
    rig.run(["", "q"])
    assert "Buenas." in rig.out
    assert "sin voz" in rig.out
    assert "play" not in rig.events


def test_playback_error_is_reported():
    rig = Rig(
        heard=[AUDIO],
        texts=["hola"],
        answers=["Buenas."],
        play_error=AudioError("No puedo usar el altavoz."),
    )
    assert rig.run(["", "q"]) == 0
    assert "No puedo usar el altavoz." in rig.out


@pytest.mark.parametrize("keys", [["q"], ["salir"], ["Q"], [], [KeyboardInterrupt()]])
def test_quit_words_and_eof_exit_zero(keys):
    rig = Rig()
    assert rig.run(keys) == 0
    assert rig.events == []


# --- confirmation by voice, end to end with the real agent -------------------------------


class ScriptedClient:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.calls = []

    def chat(self, messages, tools):
        self.calls.append(copy.deepcopy(messages))
        return next(self._responses)


def _agent(tmp_path, opened):
    registry = Registry()

    def prepare(args):
        url = args["url"]

        def do_open():
            opened.append(url)
            return "Abierto."

        return Pending(say=f"Voy a abrir {url}. ¿Lo hago?", run=do_open)

    registry.register(Tool("abrir", "abre", {"type": "object"}, prepare))
    ask = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "1",
                "type": "function",
                "function": {
                    "name": "abrir",
                    "arguments": json.dumps({"url": "https://example.net/x"}),
                },
            }
        ],
    }
    client = ScriptedClient([ask, {"role": "assistant", "content": "Dime más."}])
    return Agent(client, registry, Confirmer(), ActionLog(tmp_path / "a.db"))


def _voice_session(agent, texts):
    rig = Rig(heard=[AUDIO] * len(texts), texts=texts)
    rig.reply = agent.reply  # real agent, fake hardware
    rig.run([""] * len(texts) + ["q"])
    return rig


def test_voice_yes_executes_the_action_once(tmp_path):
    opened = []
    _voice_session(_agent(tmp_path, opened), ["abre example", "Sí."])
    assert opened == ["https://example.net/x"]


def test_voice_ambiguous_answer_does_not_execute(tmp_path):
    opened = []
    rig = _voice_session(_agent(tmp_path, opened), ["abre example", "vale"])
    assert opened == []
    assert any("https://example.net/x" in line for line in rig.out)  # shown on screen too


def test_no_files_written(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    rig = Rig(heard=[AUDIO, None], texts=["hola"], answers=["Buenas."])
    rig.run(["", "", "q"])
    assert list(work.iterdir()) == []


class _Owner:
    def __init__(self, answer):
        self.answer = answer
        self.seen = []

    def is_owner(self, audio):
        self.seen.append(audio)
        return self.answer


def test_voice_loop_tells_the_agent_who_spoke():
    rig = Rig(heard=[np.ones(10)], texts=["hola"], answers=["hey"])
    rig.speaker = _Owner(False)
    rig.run(["", "q"])
    assert rig.voice_ok is False
    assert len(rig.speaker.seen) == 1


def test_voice_loop_without_a_profile_passes_none():
    rig = Rig(heard=[np.ones(10)], texts=["hola"], answers=["hey"])
    rig.run(["", "q"])
    assert rig.voice_ok is None


def test_an_unusable_voice_print_counts_as_no_profile():
    from asistente.speaker import SpeakerError
    from asistente.voice_cli import owner_check

    class Mismatch:
        def is_owner(self, audio):
            raise SpeakerError("no encaja")

    assert owner_check(Mismatch(), np.ones(10)) is None


def test_transcription_failure_is_logged_and_the_loop_continues(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    rig = Rig(heard=[AUDIO])
    rig.transcribe = lambda audio: (_ for _ in ()).throw(RuntimeError("boom"))
    assert rig.run(["", "q"]) == 0
    assert any("No he podido transcribir" in line and "errores.log" in line for line in rig.out)
    assert "RuntimeError: boom" in (tmp_path / "errores.log").read_text(encoding="utf-8")
    assert "reply" not in rig.events


class Window:
    """Records the leaf states in the rig's shared event list."""

    def __init__(self, events):
        self.events = events

    def estado(self, name, quieto=False):
        self.events.append(f"[{name}]")

    def voz(self, levels, step):
        self.events.append(f"voz {len(levels)}")


def test_leaf_follows_the_voice_turn():
    rig = Rig(heard=[AUDIO], texts=["hola"], answers=["Buenas."])
    feed = iter(["", "q"])
    run_voice(
        rig,
        rig,
        rig,
        rig,
        rig,
        input_fn=lambda p="": next(feed),
        print_fn=rig.out.append,
        ventana=Window(rig.events),
    )
    assert rig.events == [
        "[reposo]",
        "[escuchando]",
        "record",
        "[pensando]",
        "transcribe",
        "reply",
        "synth",
        "voz 1",
        "[hablando]",
        "play",
        "[reposo]",
    ]
