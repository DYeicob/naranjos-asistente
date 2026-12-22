# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np

from asistente.audio import AudioError
from asistente.listen import run_listen

_SPEECH = np.full(1600, 0.1, dtype=np.float32)


class Mic:
    """Each item: an array (heard), None (silence), an AudioError, or the end (Ctrl+C)."""

    def __init__(self, script):
        self.script = list(script)

    def record_utterance(self):
        if not self.script:
            raise KeyboardInterrupt
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class STT:
    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = 0
        self.languages = []

    def transcribe(self, audio, language="es"):
        self.calls += 1
        self.languages.append(language)
        return self.texts.pop(0)


class Agent:
    def __init__(self, answers=None, pending_after=()):
        self.heard = []
        self.answers = list(answers or [])
        self.pending_after = set(pending_after)
        self.awaiting_confirmation = False
        self.voice_oks = []

    def reply(self, text, voice_ok=None):
        self.heard.append(text)
        self.voice_oks.append(voice_ok)
        self.awaiting_confirmation = len(self.heard) in self.pending_after
        return self.answers.pop(0) if self.answers else "vale"


class Voice:
    def synthesize(self, text):
        return np.zeros(10, dtype=np.float32), 22050


class Out:
    def __init__(self):
        self.played = 0

    def play(self, audio, rate):
        self.played += 1


def _run(mic_script, texts, agent=None, phrase="oye naranjos"):
    agent = agent or Agent()
    stt, out, printed = STT(texts), Out(), []
    code = run_listen(agent, Mic(mic_script), stt, Voice(), out, (phrase,), printed.append)
    return code, agent, stt, out, printed


def test_ignores_speech_without_the_wake_phrase():
    code, agent, stt, _, printed = _run([_SPEECH, _SPEECH], ["qué hora es", "hola"])
    assert code == 0
    assert agent.heard == []
    assert stt.calls == 2
    assert not any(line.startswith("Tú:") for line in printed)


def test_wake_phrase_and_command_in_one_sentence():
    code, agent, _, out, printed = _run([_SPEECH], ["Oye naranjos, ¿qué hora es?"])
    assert code == 0
    assert agent.heard == ["¿qué hora es?"]
    assert "Tú: ¿qué hora es?" in printed
    assert out.played == 1


def test_wake_phrase_alone_then_command():
    _, agent, _, out, printed = _run([_SPEECH, _SPEECH], ["Oye naranjos.", "abre campus"])
    assert agent.heard == ["abre campus"]
    assert "Te escucho…" in printed
    assert out.played == 2  # the short "¿Sí?" prompt and the answer


def test_wake_phrase_alone_then_silence():
    _, agent, _, _, printed = _run([_SPEECH, None], ["Oye naranjos"])
    assert agent.heard == []
    assert "No te he oído." in printed


def test_confirmation_answer_needs_no_wake_phrase():
    agent = Agent(answers=["Voy a abrir X. ¿Lo hago?", "Abierto."], pending_after={1})
    _, agent, _, _, _ = _run([_SPEECH, _SPEECH], ["oye naranjos abre example.org", "sí"], agent)
    assert agent.heard == ["abre example.org", "sí"]


def test_without_pending_confirmation_a_bare_yes_is_ignored():
    _, agent, _, _, _ = _run([_SPEECH], ["sí"])
    assert agent.heard == []


def test_silence_does_not_transcribe():
    _, _, stt, _, _ = _run([None, None, None], [])
    assert stt.calls == 0


def test_transient_audio_error_continues_but_repeated_errors_stop():
    err = AudioError("sin micro")
    code, _, _, _, _ = _run([err, _SPEECH], ["nada"])
    assert code == 0
    code, _, _, _, printed = _run([err, err, err, _SPEECH], ["nada"])
    assert code == 2
    assert "sin micro" in printed


def test_transcription_failure_does_not_stop_listening(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))

    class Broken(STT):
        def transcribe(self, audio):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("boom")
            return super().transcribe(audio)

    agent, printed = Agent(), []
    stt = Broken(["oye naranjos qué hora es"])
    run_listen(
        agent, Mic([_SPEECH, _SPEECH]), stt, Voice(), Out(), ("oye naranjos",), printed.append
    )
    assert agent.heard == ["qué hora es"]
    assert any("errores.log" in line for line in printed)  # says where the details are
    assert "RuntimeError: boom" in (tmp_path / "errores.log").read_text(encoding="utf-8")


def test_status_line_is_shown_when_sleeping():
    _, _, _, _, printed = _run([], [])
    assert any("Oye naranjos" in line for line in printed)


class Owner:
    def __init__(self, answers):
        self.answers = list(answers)

    def is_owner(self, audio):
        return self.answers.pop(0)


def test_listen_checks_the_voice_of_the_utterance_that_carries_the_command():
    agent = Agent()
    owner = Owner([True])
    run_listen(
        agent,
        Mic([_SPEECH]),
        STT(["oye naranjos abre campus"]),
        Voice(),
        Out(),
        ("oye naranjos",),
        print,
        speaker=owner,
    )
    assert agent.voice_oks == [True]


def test_listen_two_part_command_checks_the_second_utterance():
    agent = Agent()
    owner = Owner([False])
    run_listen(
        agent,
        Mic([_SPEECH, _SPEECH]),
        STT(["oye naranjos", "abre campus"]),
        Voice(),
        Out(),
        ("oye naranjos",),
        print,
        speaker=owner,
    )
    assert agent.voice_oks == [False]
    assert owner.answers == []  # checked once, on the command, not on the wake phrase


def test_listen_without_profile_passes_none():
    _, agent, _, _, _ = _run([_SPEECH], ["oye naranjos hola"])
    assert agent.voice_oks == [None]


# --- pending confirmation in hands-free mode -----------------------------------------------


class PendingAgent(Agent):
    def __init__(self):
        super().__init__(answers=["Voy a abrir X. ¿Lo hago?", "Abierto."], pending_after={1})
        self.cancelled = 0

    def cancel_pending(self):
        self.cancelled += 1
        self.awaiting_confirmation = False


def test_unrelated_speech_while_waiting_cancels_without_reaching_the_model():
    agent = PendingAgent()
    _, agent, _, _, printed = _run(
        [_SPEECH, _SPEECH], ["oye naranjos abre x", "y qué hacemos mañana"], agent
    )
    assert agent.heard == ["abre x"]
    assert agent.cancelled == 1
    assert "Cancelado." in printed


def test_wake_phrase_before_the_answer_is_ignored():
    agent = PendingAgent()
    _run([_SPEECH, _SPEECH], ["oye naranjos abre x", "Oye naranjos, sí"], agent)
    assert agent.heard == ["abre x", "sí"]


def test_pending_confirmation_expires_after_two_silences():
    agent = PendingAgent()
    _, agent, _, _, printed = _run(
        [_SPEECH, None, None, _SPEECH], ["oye naranjos abre x", "sí"], agent
    )
    assert agent.cancelled == 1
    assert agent.heard == ["abre x"]  # the late "sí" is not an answer any more
    assert any("cancelo" in line for line in printed)


def test_ctrl_c_while_answering_exits_cleanly():
    class Interrupting(Agent):
        def reply(self, text, voice_ok=None):
            raise KeyboardInterrupt

    code, _, _, _, _ = _run([_SPEECH], ["oye naranjos hola"], Interrupting())
    assert code == 0


def test_shows_what_it_heard_when_an_answer_cancels():
    agent = PendingAgent()
    _, _, _, _, printed = _run(
        [_SPEECH, _SPEECH], ["oye naranjos abre x", "y qué hacemos mañana"], agent
    )
    assert "Tú: y qué hacemos mañana" in printed


def _run_savia(mic_script, texts):
    from asistente.wake import DEFAULT_WAKES

    agent, stt, printed = Agent(), STT(texts), []
    run_listen(agent, Mic(mic_script), stt, Voice(), Out(), DEFAULT_WAKES, printed.append)
    return agent, stt, printed


def test_an_english_wake_phrase_is_found_in_a_second_english_pass():
    # Whisper in Spanish mangles "hey Savia"; the same audio, in English, has it.
    agent, stt, _ = _run_savia(
        [_SPEECH], ["Es a vía, guat taim is it", "Hey Savia, what time is it?"]
    )
    assert stt.languages == ["es", "en"]
    assert agent.heard == ["what time is it?"]


def test_no_english_pass_when_the_spanish_one_already_woke():
    agent, stt, _ = _run_savia([_SPEECH], ["Oye Savia, qué hora es"])
    assert stt.languages == ["es"]
    assert agent.heard == ["qué hora es"]


def test_spanish_only_phrases_need_no_english_pass():
    agent, stt = Agent(), STT(["hola qué tal"])
    run_listen(agent, Mic([_SPEECH]), stt, Voice(), Out(), ("oye zumo",), print)
    assert stt.languages == ["es"]


def test_speech_without_a_wake_phrase_in_either_language_is_ignored():
    agent, stt, _ = _run_savia([_SPEECH], ["Fue una decisión sabia", "It was a wise decision"])
    assert stt.languages == ["es", "en"]
    assert agent.heard == []


def test_the_command_after_an_english_wake_alone_is_heard_in_spanish():
    agent, stt, _ = _run_savia([_SPEECH, _SPEECH], ["Güeik ap", "Wake up, Savia.", "qué hora es"])
    assert stt.languages == ["es", "en", "es"]
    assert agent.heard == ["qué hora es"]


def test_sleeping_line_names_savia():
    _, _, printed = _run_savia([], [])
    assert "Oye Savia" in printed[0]


class Window:
    def __init__(self):
        self.states = []

    def estado(self, name, quieto=False):
        if not self.states or self.states[-1] != name:
            self.states.append(name)

    def voz(self, levels, step):
        pass


def _states(mic_script, texts, agent=None):
    win = Window()
    run_listen(
        agent or Agent(),
        Mic(mic_script),
        STT(texts),
        Voice(),
        Out(),
        ("oye naranjos",),
        lambda s: None,
        ventana=win,
    )
    return win.states


def test_leaf_stays_at_rest_while_asleep_even_when_it_hears_speech():
    assert _states([_SPEECH, _SPEECH], ["qué hora es", "hola"]) == ["reposo"]


def test_leaf_thinks_and_speaks_after_the_wake_phrase():
    assert _states([_SPEECH], ["Oye naranjos, ¿qué hora es?"]) == [
        "reposo",
        "pensando",
        "hablando",
        "reposo",
    ]


def test_leaf_listens_after_a_bare_wake_phrase():
    assert _states([_SPEECH, _SPEECH], ["Oye naranjos.", "abre campus"]) == [
        "reposo",
        "hablando",
        "escuchando",
        "pensando",
        "hablando",
        "reposo",
    ]


def test_leaf_listens_while_waiting_for_a_yes_or_no():
    agent = Agent(answers=["¿Lo hago?", "Hecho."], pending_after={1})
    states = _states([_SPEECH, _SPEECH], ["oye naranjos abre x", "sí"], agent)
    assert states == [
        "reposo",
        "pensando",
        "hablando",
        "escuchando",
        "pensando",
        "hablando",
        "reposo",
    ]
