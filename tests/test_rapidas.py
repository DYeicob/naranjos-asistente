# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime

import pytest

from asistente import rapidas
from asistente.confirm import Pending

NOW = datetime(2026, 12, 22, 9, 5)
SINK = "@DEFAULT_AUDIO_SINK@"


class FakeRun:
    def __init__(self, code=0):
        self.calls, self.code = [], code

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        return type("R", (), {"returncode": self.code})()


def _quick(apps=None, run=None, launched=None, which=None, platform="linux"):
    run = run if run is not None else FakeRun()
    launched = launched if launched is not None else []
    return rapidas.make_handler(
        apps or {},
        run=run,
        launch=launched.append,
        which=which or (lambda name: f"/usr/bin/{name}"),
        platform=platform,
        now=lambda: NOW,
    )


@pytest.mark.parametrize(
    ("said", "argv", "answer"),
    [
        ("Sube el volumen", ["wpctl", "set-volume", "-l", "1.0", SINK, "5%+"], "Subo el volumen."),
        (
            "baja un poco el volumen.",
            ["wpctl", "set-volume", "-l", "1.0", SINK, "5%-"],
            "Bajo el volumen.",
        ),
        (
            "Pon el volumen al 40",
            ["wpctl", "set-volume", "-l", "1.0", SINK, "40%"],
            "Volumen al 40 %.",
        ),
        (
            "volumen al 300 por ciento",
            ["wpctl", "set-volume", "-l", "1.0", SINK, "100%"],
            "Volumen al 100 %.",
        ),
        ("Silencio, por favor", ["wpctl", "set-mute", SINK, "1"], "Silenciado."),
        ("Quita el silencio", ["wpctl", "set-mute", SINK, "0"], "Sonido activado."),
        ("Pausa", ["playerctl", "pause"], "Pausa."),
        ("Sigue la música", ["playerctl", "play"], "Sigo."),
        ("Siguiente canción", ["playerctl", "next"], "Siguiente."),
        ("La anterior", ["playerctl", "previous"], "Anterior."),
        ("Brillo al 60", ["brightnessctl", "set", "60%"], "Brillo al 60 %."),
        ("brillo al 0", ["brightnessctl", "set", "5%"], "Brillo al 5 %."),
        ("Sube el brillo", ["brightnessctl", "set", "+10%"], "Subo el brillo."),
        ("baja el brillo", ["brightnessctl", "set", "10%-"], "Bajo el brillo."),
        ("Bloquea el equipo", ["loginctl", "lock-session"], "Bloqueando."),
    ],
)
def test_each_phrase_runs_its_fixed_argument_list(said, argv, answer):
    run = FakeRun()
    assert _quick(run=run)(said) == answer
    assert run.calls == [[f"/usr/bin/{argv[0]}", *argv[1:]]]


def test_time_and_date_need_no_program():
    run = FakeRun()
    quick = _quick(run=run)
    assert quick("¿Qué hora es?") == "Son las 9:05."
    assert quick("qué día es hoy") == "Hoy es martes, 22 de diciembre de 2026."
    assert run.calls == []


@pytest.mark.parametrize(
    "said",
    [
        "dime cómo se sube el volumen",
        "¿por qué se pausa la música?",
        "no apagues el equipo",
        "qué hora es en Tokio",
        "",
    ],
)
def test_a_command_inside_another_sentence_goes_to_the_model(said):
    run = FakeRun()
    assert _quick(run=run)(said) is None
    assert run.calls == []


def test_open_an_app_only_from_the_users_list():
    launched = []
    quick = _quick(apps={"firefox": "firefox.desktop", "terminal": "foot"}, launched=launched)
    assert quick("Abre Firefox") == "Abriendo firefox."
    assert quick("abre la terminal") == "Abriendo terminal."
    assert launched == [["/usr/bin/gtk-launch", "firefox"], ["/usr/bin/foot"]]


def test_an_app_not_in_the_list_goes_to_the_model_and_nothing_runs():
    launched = []
    assert _quick(apps={}, launched=launched)("abre firefox") is None
    assert launched == []


def test_power_off_and_reboot_only_after_a_yes():
    run = FakeRun()
    quick = _quick(run=run)
    for said, verb, argv in (
        ("Apaga el ordenador", "apagar", "poweroff"),
        ("reinicia el equipo", "reiniciar", "reboot"),
    ):
        pending = quick(said)
        assert isinstance(pending, Pending)
        assert pending.say == f"Voy a {verb} el equipo. ¿Lo hago?"
        assert run.calls == []
        pending.run()
        assert run.calls == [["/usr/bin/systemctl", argv]]
        run.calls.clear()


def test_a_missing_program_says_which_package_to_install():
    quick = _quick(which=lambda name: None)
    assert quick("pausa") == "Me falta playerctl: instala el paquete playerctl."
    assert quick("sube el volumen") == "Me falta wpctl: instala el paquete wireplumber."


def test_a_failing_program_is_reported_without_a_traceback():
    assert _quick(run=FakeRun(code=1))("pausa") == "No hay ningún reproductor abierto."
    assert _quick(run=FakeRun(code=1))("brillo al 50") == "No he podido: brightnessctl ha fallado."

    def boom(argv, **kwargs):
        raise OSError("no")

    assert _quick(run=boom)("silencio") == "No he podido: wpctl ha fallado."


def test_outside_linux_only_time_and_date_work():
    run = FakeRun()
    quick = _quick(run=run, platform="win32")
    assert quick("sube el volumen") == "Eso de momento solo lo sé hacer en Linux."
    assert quick("qué hora es") == "Son las 9:05."
    assert run.calls == []
