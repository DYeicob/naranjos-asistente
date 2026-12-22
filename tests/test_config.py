# SPDX-License-Identifier: GPL-3.0-or-later
import re
from pathlib import Path

import pytest

from asistente import config, models
from asistente.config import ConfigError, load_config


def _write(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_openrouter_requires_model(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(_write(tmp_path, 'backend = "openrouter"\n'))
    assert "model" in str(exc.value)


def test_local_backend_defaults_to_gemma(tmp_path):
    assert load_config(_write(tmp_path, 'backend = "ollama"\n')).model == "gemma-4-E4B-it"


def test_without_a_config_file_everything_has_a_default(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    cfg = load_config()
    assert cfg.backend == "local"
    assert cfg.model == "gemma-4-E4B-it"
    assert cfg.base_url == "http://127.0.0.1:8080/v1"
    assert cfg.servidor.binary == "llama-server"
    assert cfg.servidor.model_path == models.llm_path(tmp_path / "models")
    assert cfg.servidor.autostart is True


def test_load_config_missing_file_explains(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path / "no-existe.toml")
    assert "config.toml" in str(exc.value)


def test_load_config_defaults(tmp_path):
    cfg = load_config(_write(tmp_path, 'model = "m1"\n'))
    assert cfg.backend == "local"
    assert cfg.model == "m1"
    assert cfg.base_url == "http://127.0.0.1:8080/v1"
    assert cfg.sites == {}


def test_load_config_openrouter_defaults_and_sites(tmp_path):
    text = 'backend = "openrouter"\nmodel = "m2"\n[sites]\nyoutube = "https://www.youtube.com"\n'
    cfg = load_config(_write(tmp_path, text))
    assert cfg.base_url == "https://openrouter.ai/api/v1"
    assert cfg.sites == {"youtube": "https://www.youtube.com"}


def test_load_config_rejects_bad_backend_and_site(tmp_path):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'backend = "otro"\nmodel = "m"\n'))
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'model = "m"\n[sites]\nx = "http://inseguro.com"\n'))


def test_get_api_key_uses_keyring_service(monkeypatch):
    seen = {}

    def fake(service, name):
        seen["args"] = (service, name)
        return "valor"

    monkeypatch.setattr(config.keyring, "get_password", fake)
    assert config.get_api_key() == "valor"
    assert seen["args"] == ("asistente", "openrouter")


def test_get_api_key_without_backend_returns_none(monkeypatch):
    def boom(service, name):
        raise config.keyring.errors.KeyringError("sin backend")

    monkeypatch.setattr(config.keyring, "get_password", boom)
    assert config.get_api_key() is None


def test_voz_defaults_when_missing(tmp_path):
    cfg = load_config(_write(tmp_path, 'model = "m"\n'))
    assert cfg.voz.stt_model == "small"
    assert cfg.voz.voice == models.DEFAULT_VOICE
    assert cfg.voz.input_device is None
    assert cfg.voz.output_device is None


def test_voz_values_parsed(tmp_path):
    text = 'model = "m"\n[voz]\nstt_model = "base"\ninput_device = 2\noutput_device = "pipewire"\n'
    cfg = load_config(_write(tmp_path, text))
    assert cfg.voz.stt_model == "base"
    assert cfg.voz.input_device == 2
    assert cfg.voz.output_device == "pipewire"


def test_voz_rejects_unknown_stt_model(tmp_path):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'model = "m"\n[voz]\nstt_model = "gigante"\n'))


def test_voz_rejects_unknown_voice(tmp_path):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'model = "m"\n[voz]\nvoice = "no-existe"\n'))


def test_voz_rejects_bad_device_type(tmp_path):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'model = "m"\n[voz]\ninput_device = true\n'))
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, 'model = "m"\n[voz]\noutput_device = 1.5\n'))


def test_silence_seconds_default_and_parsed(tmp_path):
    assert load_config(_write(tmp_path, 'model = "m"\n')).voz.silence_seconds == 1.5
    cfg = load_config(_write(tmp_path, 'model = "m"\n[voz]\nsilence_seconds = 2\n'))
    assert cfg.voz.silence_seconds == 2


@pytest.mark.parametrize("value", ["true", '"1.5"', "0.1", "10", "-1"])
def test_silence_seconds_rejects_bad_values(tmp_path, value):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, f'model = "m"\n[voz]\nsilence_seconds = {value}\n'))


def test_ollama_is_an_alias_of_local_and_keeps_its_port(tmp_path):
    cfg = load_config(_write(tmp_path, 'backend = "ollama"\nmodel = "m"\n'))
    assert cfg.backend == "local"
    assert cfg.base_url == "http://127.0.0.1:11434/v1"


def test_servidor_section_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_HOME", str(tmp_path))
    cfg = load_config(_write(tmp_path, 'model = "m"\n'))
    assert cfg.servidor.binary == "llama-server"
    assert cfg.servidor.model_path == models.llm_path(tmp_path / "models")
    assert cfg.servidor.autostart is True


def test_servidor_section_parsed(tmp_path):
    text = (
        'model = "m"\n[servidor]\nbinary = "/opt/llama/llama-server"\n'
        'model_path = "~/modelos/g.gguf"\nthreads = 6\ncontext = 4096\nautostart = false\n'
    )
    cfg = load_config(_write(tmp_path, text))
    s = cfg.servidor
    assert s.binary == "/opt/llama/llama-server"
    assert s.model_path == Path.home() / "modelos" / "g.gguf"  # ~ expanded, any separator
    assert (s.threads, s.context, s.autostart) == (6, 4096, False)


@pytest.mark.parametrize(
    "line",
    [
        "threads = 0",
        'threads = "8"',
        "context = 100",
        'autostart = "si"',
        "binary = 3",
        "model_path = 5",
    ],
)
def test_servidor_section_rejects_bad_values(tmp_path, line):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, f'model = "m"\n[servidor]\n{line}\n'))


def test_wake_phrases_default_to_the_eight_savia_combinations(tmp_path):
    from asistente.wake import DEFAULT_WAKES

    assert load_config(_write(tmp_path, 'model = "m"\n')).voz.wake_phrases == DEFAULT_WAKES


def test_a_single_custom_phrase_is_kept_as_it_is(tmp_path):
    text = 'model = "m"\n[voz]\npalabra_activacion = "  Oye Naranjos "\n'
    assert load_config(_write(tmp_path, text)).voz.wake_phrases == ("oye naranjos",)


def test_a_list_of_phrases(tmp_path):
    text = 'model = "m"\n[voz]\npalabra_activacion = ["Oye Zumo", "hey zumo"]\n'
    assert load_config(_write(tmp_path, text)).voz.wake_phrases == ("oye zumo", "hey zumo")


@pytest.mark.parametrize("value", ["[]", '["oye zumo", "a"]', '["oye zumo", 3]'])
def test_wake_phrase_list_rejects_bad_values(tmp_path, value):
    with pytest.raises(ConfigError, match="palabra_activacion"):
        load_config(_write(tmp_path, f'model = "m"\n[voz]\npalabra_activacion = {value}\n'))


@pytest.mark.parametrize("value", ['""', '"a"', "3", '"oye 123"', '"' + "x" * 41 + '"'])
def test_wake_phrase_rejects_bad_values(tmp_path, value):
    with pytest.raises(ConfigError, match="palabra_activacion"):
        load_config(_write(tmp_path, f'model = "m"\n[voz]\npalabra_activacion = {value}\n'))


def test_owner_threshold_default_and_custom(tmp_path):
    assert load_config(_write(tmp_path, 'model = "m"\n')).voz.owner_threshold == 0.5
    text = 'model = "m"\n[voz]\numbral_dueno = 0.62\n'
    assert load_config(_write(tmp_path, text)).voz.owner_threshold == 0.62


@pytest.mark.parametrize("value", ["0", "1", "1.5", "-0.2", '"0.5"', "true"])
def test_owner_threshold_rejects_bad_values(tmp_path, value):
    with pytest.raises(ConfigError, match="umbral_dueno"):
        load_config(_write(tmp_path, f'model = "m"\n[voz]\numbral_dueno = {value}\n'))


def test_wake_phrase_must_have_comparable_letters(tmp_path):
    with pytest.raises(ConfigError, match="palabra_activacion"):
        load_config(_write(tmp_path, 'model = "m"\n[voz]\npalabra_activacion = "ßß"\n'))


def test_window_defaults_draw_the_animated_leaf(tmp_path):
    cfg = load_config(_write(tmp_path, ""))
    assert (cfg.ventana.hoja, cfg.ventana.animacion) == (True, True)


def test_window_keys_can_turn_the_leaf_off_or_still(tmp_path):
    cfg = load_config(_write(tmp_path, "[ventana]\nhoja = false\nanimacion = false\n"))
    assert (cfg.ventana.hoja, cfg.ventana.animacion) == (False, False)


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ('[ventana]\nhoja = "si"\n', "hoja"),
        ("[ventana]\nanimacion = 3\n", "animacion"),
        ('ventana = "no"\n', "[ventana]"),
    ],
)
def test_window_keys_must_be_booleans(tmp_path, text, key):
    with pytest.raises(ConfigError, match=re.escape(key)):
        load_config(_write(tmp_path, text))


def test_apps_are_desktop_ids_or_bare_program_names(tmp_path):
    text = 'model = "m"\n[apps]\nfirefox = "firefox.desktop"\nterminal = "foot"\n'
    assert load_config(_write(tmp_path, text)).apps == {
        "firefox": "firefox.desktop",
        "terminal": "foot",
    }
    assert load_config(_write(tmp_path, 'model = "m"\n')).apps == {}


@pytest.mark.parametrize(
    "target", ["foot -e rm -rf ~", "sh -c x", "../x", "/usr/bin/foot", "a;b", "", "x" * 200]
)
def test_apps_never_carry_arguments_or_paths(tmp_path, target):
    with pytest.raises(ConfigError) as exc:
        load_config(_write(tmp_path, f'model = "m"\n[apps]\nmal = "{target}"\n'))
    assert "«mal»" in str(exc.value)
