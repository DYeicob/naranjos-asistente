# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente import cli
from asistente.cli import main


class FakeClient:
    def __init__(self):
        self.calls = []

    def chat(self, messages, tools):
        self.calls.append(messages)
        return {"role": "assistant", "content": "Hola desde el modelo."}


def _run(tmp_path, monkeypatch, config_text, inputs, client=None):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    cfg = tmp_path / "config.toml"
    cfg.write_text(config_text, encoding="utf-8")
    feed = iter(inputs)
    out = []

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    code = main([], input_fn=fake_input, print_fn=out.append, client=client)
    return code, out


def test_cli_runs_one_turn_and_exits(tmp_path, monkeypatch):
    client = FakeClient()
    code, out = _run(tmp_path, monkeypatch, 'model = "m"\n', ["hola", "salir"], client)
    assert code == 0
    assert "Hola desde el modelo." in out
    assert len(client.calls) == 1


def test_cli_exits_on_eof(tmp_path, monkeypatch):
    code, _ = _run(tmp_path, monkeypatch, 'model = "m"\n', [], FakeClient())
    assert code == 0


def test_cli_skips_empty_lines(tmp_path, monkeypatch):
    client = FakeClient()
    _run(tmp_path, monkeypatch, 'model = "m"\n', ["", "   ", "salir"], client)
    assert client.calls == []


def test_cli_missing_model_prints_help_and_returns_2(tmp_path, monkeypatch):
    code, out = _run(tmp_path, monkeypatch, 'backend = "openrouter"\n', ["hola"], FakeClient())
    assert code == 2
    assert any("model" in line for line in out)


def test_cli_openrouter_without_key_returns_2(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "get_api_key", lambda *a, **k: None)
    code, out = _run(tmp_path, monkeypatch, 'backend = "openrouter"\nmodel = "m"\n', ["hola"], None)
    assert code == 2
    assert any("keyring" in line for line in out)


# --- voice mode ---------------------------------------------------------------------------

import numpy as np

from asistente import audio, models
from asistente.voice_cli import VoiceDeps

_AUDIO = np.full(1600, 0.1, dtype=np.float32)


class _FakeIn:
    def record_utterance(self):
        return _AUDIO


class _FakeSTT:
    def transcribe(self, audio_data):
        return "hola"


class _FakeVoice:
    def synthesize(self, text):
        return np.ones(10, dtype=np.float32), 22050


class _FakeOut:
    def play(self, audio_data, rate):
        pass


def _fake_deps():
    return VoiceDeps(_FakeIn(), _FakeSTT(), _FakeVoice(), _FakeOut())


def _run_voice(tmp_path, monkeypatch, inputs, voice_deps=None, client=None):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    feed = iter(inputs)
    out = []

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    code = main(
        ["--voz"],
        input_fn=fake_input,
        print_fn=out.append,
        client=client or FakeClient(),
        voice_deps=voice_deps,
    )
    return code, out


def _no_audio_problem(monkeypatch):
    monkeypatch.setattr(audio, "ensure_available", lambda *a, **k: None)


def test_voz_flag_runs_voice_loop(tmp_path, monkeypatch):
    code, out = _run_voice(tmp_path, monkeypatch, ["", "q"], voice_deps=_fake_deps())
    assert code == 0
    assert "Tú: hola" in out
    assert "Hola desde el modelo." in out


def _forbid_downloads(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not download")

    monkeypatch.setattr(models, "ensure_whisper", boom)
    monkeypatch.setattr(models, "ensure_voice", boom)


def test_voz_asks_before_downloading_and_declines(tmp_path, monkeypatch):
    _no_audio_problem(monkeypatch)
    monkeypatch.setattr(models, "whisper_ready", lambda *a, **k: False)
    monkeypatch.setattr(models, "voice_ready", lambda *a, **k: False)
    _forbid_downloads(monkeypatch)
    code, out = _run_voice(tmp_path, monkeypatch, ["n"])
    assert code == 2
    assert any("huggingface.co" in line for line in out)


def test_voz_downloads_after_yes(tmp_path, monkeypatch):
    _no_audio_problem(monkeypatch)
    monkeypatch.setattr(models, "whisper_ready", lambda *a, **k: False)
    monkeypatch.setattr(models, "voice_ready", lambda *a, **k: False)
    calls = []
    monkeypatch.setattr(
        models, "ensure_whisper", lambda name, d: calls.append(("whisper", name)) or d / "w"
    )
    monkeypatch.setattr(
        models,
        "ensure_voice",
        lambda name, d, client=None: calls.append(("voice", name)) or d / "v",
    )
    code, _ = _run_voice(tmp_path, monkeypatch, ["s", "q"])
    assert code == 0
    assert calls == [("whisper", "small"), ("voice", models.DEFAULT_VOICE)]


def test_voz_does_not_ask_when_models_are_ready(tmp_path, monkeypatch):
    _no_audio_problem(monkeypatch)
    monkeypatch.setattr(models, "whisper_ready", lambda *a, **k: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a, **k: True)
    monkeypatch.setattr(models, "ensure_whisper", lambda name, d: d / "w")
    monkeypatch.setattr(models, "ensure_voice", lambda name, d, client=None: d / "v")
    prompts = []
    feed = iter(["q"])

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(feed)

    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    code = main(["--voz"], input_fn=fake_input, print_fn=lambda s: None, client=FakeClient())
    assert code == 0
    assert not any("Descargo" in p for p in prompts)


def test_voz_model_download_failure_returns_2(tmp_path, monkeypatch):
    _no_audio_problem(monkeypatch)
    monkeypatch.setattr(models, "whisper_ready", lambda *a, **k: True)
    monkeypatch.setattr(models, "voice_ready", lambda *a, **k: True)

    def fail(*a, **k):
        raise models.ModelError("hash incorrecto")

    monkeypatch.setattr(models, "ensure_whisper", fail)
    code, out = _run_voice(tmp_path, monkeypatch, ["q"])
    assert code == 2
    assert "hash incorrecto" in out


def test_voz_without_portaudio_returns_2(tmp_path, monkeypatch):
    def boom():
        raise OSError("PortAudio library not found")

    monkeypatch.setattr(audio, "_import_sounddevice", boom)
    _forbid_downloads(monkeypatch)
    code, out = _run_voice(tmp_path, monkeypatch, [])
    assert code == 2
    assert any("PortAudio" in line for line in out)


# --- local model server ---------------------------------------------------------------------

from asistente.server import LocalServer, ServerError


class _FakeServer:
    def __init__(self, error=None):
        self.error = error
        self.started = False
        self.stopped = False

    def ensure_running(self):
        if self.error:
            raise ServerError(self.error)
        self.started = True
        return True

    def stop(self):
        self.stopped = True


def _run_with_server(tmp_path, monkeypatch, server, inputs):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    cfg = tmp_path / "config.toml"
    cfg.write_text('model = "m"\n', encoding="utf-8")
    feed = iter(inputs)
    out = []

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    code = main([], input_fn=fake_input, print_fn=out.append, client=FakeClient(), server=server)
    return code, out


def test_cli_starts_the_server_and_stops_it_on_exit(tmp_path, monkeypatch):
    server = _FakeServer()
    code, out = _run_with_server(tmp_path, monkeypatch, server, ["hola", "salir"])
    assert code == 0
    assert server.started and server.stopped
    assert "Hola desde el modelo." in out


def test_cli_reports_a_server_error_and_returns_2(tmp_path, monkeypatch):
    server = _FakeServer(error="No encuentro llama-server.")
    code, out = _run_with_server(tmp_path, monkeypatch, server, ["hola"])
    assert code == 2
    assert "No encuentro llama-server." in out


def _cfg(tmp_path, text):
    from asistente.config import load_config

    path = tmp_path / "c.toml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)


def test_make_server_only_for_local_backend_with_a_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    local = _cfg(tmp_path, 'model = "m"\n[servidor]\nmodel_path = "/x/m.gguf"\n')
    assert isinstance(cli.make_server(local), LocalServer)
    assert isinstance(cli.make_server(_cfg(tmp_path, 'model = "m"\n')), LocalServer)
    off = 'model = "m"\n[servidor]\nmodel_path = "/x/m.gguf"\nautostart = false\n'
    assert cli.make_server(_cfg(tmp_path, off)) is None
    remote = 'backend = "openrouter"\nmodel = "m"\n[servidor]\nmodel_path = "/x/m.gguf"\n'
    assert cli.make_server(_cfg(tmp_path, remote)) is None


def test_escucha_flag_runs_the_hands_free_loop(tmp_path, monkeypatch):
    class _WakeIn:
        def __init__(self):
            self.n = 0

        def record_utterance(self):
            self.n += 1
            if self.n > 1:
                raise KeyboardInterrupt
            return _AUDIO

    class _WakeSTT:
        def transcribe(self, audio_data):
            return "Oye naranjos, hola"

    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    out = []
    deps = VoiceDeps(_WakeIn(), _WakeSTT(), _FakeVoice(), _FakeOut())
    code = main(["--escucha"], print_fn=out.append, client=FakeClient(), voice_deps=deps)
    assert code == 0
    assert "Tú: hola" in out
    assert "Hola desde el modelo." in out


# --- owner voice ----------------------------------------------------------------------------

from asistente.tools import abrir_web


def test_voice_mode_refuses_effects_without_a_voice_profile(tmp_path, monkeypatch):
    opened = []
    real_make = abrir_web.make_tool
    monkeypatch.setattr(
        cli.abrir_web, "make_tool", lambda sites: real_make(sites, opener=opened.append)
    )

    class _Tooling(FakeClient):
        def chat(self, messages, tools):
            self.calls.append(messages)
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "1",
                        "function": {
                            "name": "abrir_web",
                            "arguments": '{"destino": "example.org"}',
                        },
                    }
                ],
            }

    class _Said:
        def __init__(self):
            self.texts = ["abre example.org", "sí"]

        def transcribe(self, audio_data):
            return self.texts.pop(0)

    deps = VoiceDeps(_FakeIn(), _Said(), _FakeVoice(), _FakeOut())
    code, out = _run_voice(tmp_path, monkeypatch, ["", "", "q"], voice_deps=deps, client=_Tooling())
    assert code == 0
    assert opened == []
    assert any("--alta-voz" in line for line in out)


def test_alta_voz_runs_enrolment_without_the_model_server(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    seen = {}

    def fake_enroll(audio_in, embedder, path, input_fn, print_fn):
        seen["path"] = path
        return 0

    monkeypatch.setattr(cli, "build_enroll_deps", lambda cfg, i, p: ("mic", "emb"))
    monkeypatch.setattr(cli, "run_enroll", fake_enroll)
    monkeypatch.setattr(cli, "make_server", lambda cfg: pytest.fail("server started"))
    assert main(["--alta-voz"], print_fn=print) == 0
    assert seen["path"] == tmp_path / "voz-dueno.npy"


def test_alta_voz_returns_2_when_it_cannot_prepare(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    monkeypatch.setattr(cli, "build_enroll_deps", lambda cfg, i, p: None)
    assert main(["--alta-voz"], print_fn=print) == 2


def test_ctrl_c_while_the_server_loads_stops_it_and_exits(tmp_path, monkeypatch):
    class _Slow(_FakeServer):
        def ensure_running(self):
            raise KeyboardInterrupt

    server = _Slow()
    code, _ = _run_with_server(tmp_path, monkeypatch, server, ["hola"])
    assert code == 0
    assert server.stopped


def test_cli_says_when_it_reuses_a_running_server(tmp_path, monkeypatch):
    class _Already(_FakeServer):
        def ensure_running(self):
            return False

    _, out = _run_with_server(tmp_path, monkeypatch, _Already(), ["salir"])
    assert any("ya estaba en marcha" in line for line in out)


# --- installed on the system: no config, --version, guided language-model download ---------
from asistente import __version__
from asistente.server import ModelMissingError


def test_version_flag_prints_the_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"Savia {__version__} (naranjos-asistente)\n"  # also via -m


def test_runs_without_a_config_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    out = []
    feed = iter(["hola", "salir"])
    code = main(
        [],
        input_fn=lambda p="": next(feed),
        print_fn=out.append,
        client=FakeClient(),
        server=_FakeServer(),
    )
    assert code == 0
    assert "Hola desde el modelo." in out
    assert any(line.startswith("Savia lista.") for line in out)


class _ServerWithoutModel(_FakeServer):
    """Says the model is missing until it exists on disk."""

    def __init__(self, path):
        super().__init__()
        self.path = path

    def ensure_running(self):
        if not self.path.exists():
            raise ModelMissingError(f"No encuentro el modelo {self.path}.")
        return super().ensure_running()


def _run_missing_model(tmp_path, monkeypatch, inputs, config_text=None):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    if config_text is not None:
        (tmp_path / "config.toml").write_text(config_text, encoding="utf-8")
    path = models.llm_path(tmp_path / "models")
    server = _ServerWithoutModel(path if config_text is None else tmp_path / "otro.gguf")
    feed = iter(inputs)
    out = []

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    code = main([], input_fn=fake_input, print_fn=out.append, client=FakeClient(), server=server)
    return code, out, server, path


def test_missing_default_model_asks_before_downloading_and_declines(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not download")

    monkeypatch.setattr(models, "ensure_llm", boom)
    code, out, server, _ = _run_missing_model(tmp_path, monkeypatch, ["n"])
    assert code == 2
    assert any("huggingface.co" in line and "GB" in line for line in out)
    assert server.stopped


def test_missing_default_model_downloads_after_yes_and_starts(tmp_path, monkeypatch):
    def fake_ensure(models_dir, client=None, progress=None):
        path = models.llm_path(models_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"gguf")
        progress(50, 100)
        progress(100, 100)
        return path

    monkeypatch.setattr(models, "ensure_llm", fake_ensure)
    code, out, server, _ = _run_missing_model(tmp_path, monkeypatch, ["s", "hola", "salir"])
    assert code == 0
    assert server.started
    assert any("100 %" in line for line in out)
    assert "Hola desde el modelo." in out


def test_missing_default_model_download_error_returns_2(tmp_path, monkeypatch):
    def failing(*a, **k):
        raise models.ModelError("No he podido descargar el modelo (ConnectError).")

    monkeypatch.setattr(models, "ensure_llm", failing)
    code, out, _, _ = _run_missing_model(tmp_path, monkeypatch, ["s"])
    assert code == 2
    assert any("ConnectError" in line for line in out)
    assert any("continuará" in line for line in out)


def test_missing_custom_model_does_not_offer_a_download(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not download")

    monkeypatch.setattr(models, "ensure_llm", boom)
    text = 'model = "m"\n[servidor]\nmodel_path = "~/otro.gguf"\n'
    code, out, _, _ = _run_missing_model(tmp_path, monkeypatch, ["s"], config_text=text)
    assert code == 2
    assert any("No encuentro el modelo" in line for line in out)


def test_live_session_warns_before_offering_the_language_model(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "in_ram", lambda folder, *a: True)
    monkeypatch.setattr(models, "ensure_llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    _code, out, _server, _ = _run_missing_model(tmp_path, monkeypatch, ["n"])
    warning = next(i for i, line in enumerate(out) if "RAM" in line)
    offer = next(i for i, line in enumerate(out) if "huggingface.co" in line)
    assert warning < offer


def test_live_session_warns_before_offering_the_voice_models(tmp_path, monkeypatch):
    _no_audio_problem(monkeypatch)
    monkeypatch.setattr(models, "in_ram", lambda folder, *a: True)
    monkeypatch.setattr(models, "whisper_ready", lambda *a, **k: False)
    monkeypatch.setattr(models, "voice_ready", lambda *a, **k: False)
    _forbid_downloads(monkeypatch)
    _code, out = _run_voice(tmp_path, monkeypatch, ["n"])
    assert any("RAM" in line for line in out)


class _Window:
    """Stands in for the leaf window: records what main asks of it."""

    def __init__(self, out, **kw):
        self.kw, self.out, self.events, self.closed = kw, out, [], False

    def estado(self, name, quieto=False):
        self.events.append((name, quieto))

    def nivel(self, value):
        pass

    def voz(self, levels, step):
        pass

    def print(self, *values, **kw):
        self.events.append(("print", values[0]))
        self.out.append(values[0])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True


def _run_with_window(tmp_path, monkeypatch, argv, config_text=""):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n' + config_text, encoding="utf-8")
    out, made = [], []

    def factory(**kw):
        made.append(_Window(out, **kw))
        return made[-1]

    feed = iter(["hola", "salir"])
    code = main(
        argv,
        input_fn=lambda p="": next(feed),
        print_fn=out.append,
        client=FakeClient(),
        abrir_ventana=factory,
    )
    return code, made[0], out


def test_text_mode_leaf_rests_still_thinks_and_rests_again_without_speaking(tmp_path, monkeypatch):
    code, win, _ = _run_with_window(tmp_path, monkeypatch, [])
    assert code == 0 and win.closed
    states = [e for e in win.events if e[0] != "print"]
    assert ("pensando", False) in states
    assert all(e == ("reposo", True) for e in states if e[0] != "pensando")
    assert not any(e[0] == "hablando" for e in states)
    answer = win.events.index(("print", "Hola desde el modelo."))
    assert win.events[answer - 1] == ("reposo", True)  # back to rest before the answer shows


def test_window_gets_the_config_keys_and_the_no_logo_flag(tmp_path, monkeypatch):
    _, win, _ = _run_with_window(
        tmp_path, monkeypatch, ["--sin-logo"], "[ventana]\nhoja = false\nanimacion = false\n"
    )
    assert win.kw["sin_logo"] is True
    assert (win.kw["hoja"], win.kw["animacion"]) == (False, False)


def test_help_explains_the_no_logo_flag(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "--sin-logo" in capsys.readouterr().out


def test_ctrl_c_while_thinking_exits_cleanly_and_stops_the_server(tmp_path, monkeypatch):
    class _Interrupted(FakeClient):
        def chat(self, messages, tools):
            raise KeyboardInterrupt  # Ctrl+C while the model answers

    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('model = "m"\n', encoding="utf-8")
    server, out = _FakeServer(), []
    code = main(
        [], input_fn=lambda p="": "hola", print_fn=out.append, client=_Interrupted(), server=server
    )
    assert code == 0  # no traceback: same as Ctrl+C at the prompt
    assert server.stopped
    assert out[-1] == "Hasta luego."


def test_ctrl_c_while_listening_in_voice_mode_exits_cleanly(tmp_path, monkeypatch):
    class _Mic:
        def record_utterance(self):
            raise KeyboardInterrupt

    deps = VoiceDeps(_Mic(), _FakeSTT(), _FakeVoice(), _FakeOut())
    code, out = _run_voice(tmp_path, monkeypatch, [""], voice_deps=deps)
    assert code == 0
    assert out[-1] == "Hasta luego."


def test_the_session_offers_the_reminder_tools(tmp_path, monkeypatch):
    seen = []

    class _Client(FakeClient):
        def chat(self, messages, tools):
            seen.extend(t["function"]["name"] for t in tools)
            return super().chat(messages, tools)

    _run(tmp_path, monkeypatch, 'model = "m"\n', ["hola", "salir"], _Client())
    assert {"recordar", "recordatorios", "cancelar_recordatorio"} <= set(seen)
    assert (tmp_path / "recordatorios.db").exists()


def test_quick_commands_are_answered_in_the_session_without_the_model(tmp_path, monkeypatch):
    client = FakeClient()
    code, out = _run(tmp_path, monkeypatch, 'model = "m"\n', ["¿Qué hora es?", "salir"], client)
    assert code == 0
    assert any(line.startswith("Son las ") for line in out)
    assert client.calls == []


def test_the_session_remembers_facts_across_turns(tmp_path, monkeypatch):
    import json as _json

    class _Client(FakeClient):
        def chat(self, messages, tools):
            self.calls.append(messages[0]["content"])
            if len(self.calls) == 1:
                args = _json.dumps({"dato": "Vive en Sevilla"})
                return {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "1", "function": {"name": "recordar_dato", "arguments": args}}
                    ],
                }
            return {"role": "assistant", "content": "Vale."}

    client = _Client()
    _run(
        tmp_path,
        monkeypatch,
        'model = "m"\n',
        ["recuerda que vivo en Sevilla", "hola", "salir"],
        client,
    )
    assert "Vive en Sevilla" in client.calls[-1]
    assert (tmp_path / "memoria.db").exists()
