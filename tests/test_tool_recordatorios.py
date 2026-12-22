# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime

from asistente.confirm import Pending
from asistente.tools import recordatorios as rec

NOW = datetime(2026, 12, 22, 9, 0)


class FakeRun:
    """Captures argument lists; ``active`` says which timers systemctl reports as loaded."""

    def __init__(self, fail=False, active=()):
        self.calls, self.fail, self.active = [], fail, set(active)

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        code = 1 if self.fail else 0
        if argv[0].endswith("systemctl") and argv[1:3] == ["--user", "is-active"]:
            code = 0 if argv[3] in self.active else 3
        return type("R", (), {"returncode": code})()


def _systemd(run=None):
    return rec.SystemdScheduler(run=run or FakeRun(), which=lambda name: f"/usr/bin/{name}")


def _tools(tmp_path, scheduler=None, now=NOW):
    store = rec.Store(tmp_path / "recordatorios.db")
    tools = rec.make_tools(store, scheduler, now=lambda: now)
    return store, {t.name: t for t in tools}


# --- T1: when ---------------------------------------------------------------------------


def test_a_time_later_today_is_today():
    assert rec.parse_when({"hora": "18:00"}, NOW) == datetime(2026, 12, 22, 18, 0)


def test_a_time_already_gone_is_tomorrow():
    assert rec.parse_when({"hora": "8:00"}, NOW) == datetime(2026, 12, 23, 8, 0)


def test_full_date_and_minutes_from_now():
    assert rec.parse_when({"hora": "2026-12-24 21:30"}, NOW) == datetime(2026, 12, 24, 21, 30)
    assert rec.parse_when({"en_minutos": 20}, NOW) == datetime(2026, 12, 22, 9, 20)


def test_bad_or_past_dates_are_rejected():
    for args in ({"hora": "25:00"}, {"hora": "mañana"}, {"hora": "2026-12-21 10:00"}, {}):
        assert isinstance(rec.parse_when(args, NOW), str), args
    for minutes in (0, -5, "x", 60 * 24 * 366):
        assert isinstance(rec.parse_when({"en_minutos": minutes}, NOW), str), minutes


def test_the_answer_says_when_in_words():
    assert rec.describe(datetime(2026, 12, 22, 18, 0), NOW) == "hoy a las 18:00"
    assert rec.describe(datetime(2026, 12, 23, 8, 0), NOW) == "mañana a las 8:00"
    assert rec.describe(datetime(2026, 12, 24, 21, 30), NOW) == "el 24 de diciembre a las 21:30"


# --- T2: recordar ------------------------------------------------------------------------


def test_recordar_schedules_a_systemd_timer_with_a_fixed_argument_list(tmp_path):
    run = FakeRun()
    store, tools = _tools(tmp_path, _systemd(run))
    answer = tools["recordar"].run({"texto": "llamar a mamá", "en_minutos": 20})
    assert answer == "Te aviso hoy a las 9:20: llamar a mamá."
    [item] = store.pending(NOW)
    assert run.calls == [
        [
            "/usr/bin/systemd-run",
            "--user",
            f"--unit=savia-recordatorio-{item.id}",
            "--on-calendar=2026-12-22 09:20:00",
            "--timer-property=AccuracySec=1s",
            "--expand-environment=no",
            "--collect",
            "--quiet",
            "--",
            "/usr/bin/notify-send",
            "--app-name=Savia",
            "--",
            "Savia",
            "llamar a mamá",
        ]
    ]


def test_the_text_is_one_argument_whatever_it_contains(tmp_path):
    run = FakeRun()
    _, tools = _tools(tmp_path, _systemd(run))
    nasty = '--help "x"; rm -rf ~ $(id) ${HOME} %n `id`'
    tools["recordar"].run({"texto": nasty, "hora": "18:00"})
    assert run.calls[0][-1] == nasty
    assert run.calls[0][-2:] == ["Savia", nasty]


def test_a_time_gone_by_is_tomorrow_and_the_answer_says_so(tmp_path):
    _, tools = _tools(tmp_path, _systemd())
    assert tools["recordar"].run({"texto": "café", "hora": "8:00"}) == (
        "Te aviso mañana a las 8:00: café."
    )


def test_empty_long_or_badly_timed_reminders(tmp_path):
    store, tools = _tools(tmp_path, _systemd())
    assert "qué te recuerdo" in tools["recordar"].run({"texto": " ", "hora": "18:00"})
    assert "hora" in tools["recordar"].run({"texto": "algo", "hora": "nunca"})
    tools["recordar"].run({"texto": "x" * 900, "hora": "18:00"})
    assert len(store.pending(NOW)[0].text) == rec.MAX_TEXT
    assert len(store.pending(NOW)) == 1


def test_without_systemd_it_is_kept_but_only_shown_while_open(tmp_path):
    no_systemd = rec.SystemdScheduler(run=FakeRun(), which=lambda name: None)
    store, tools = _tools(tmp_path, no_systemd)
    answer = tools["recordar"].run({"texto": "regar", "hora": "18:00"})
    assert answer == "Lo apunto para hoy a las 18:00, pero solo te avisaré si estoy abierta: regar."
    assert [r.text for r in store.pending(NOW)] == ["regar"]


def test_a_failing_systemd_run_falls_back_to_showing_it_while_open(tmp_path):
    _, tools = _tools(tmp_path, _systemd(FakeRun(fail=True)))
    assert "solo te avisaré si estoy abierta" in tools["recordar"].run(
        {"texto": "regar", "hora": "18:00"}
    )


def test_creating_a_reminder_needs_no_confirmation(tmp_path):
    _, tools = _tools(tmp_path, _systemd())
    assert isinstance(tools["recordar"].run({"texto": "a", "hora": "18:00"}), str)


# --- T3: list and cancel -------------------------------------------------------------------


def test_list_is_numbered_by_time_and_written_by_code(tmp_path):
    _, tools = _tools(tmp_path, _systemd())
    tools["recordar"].run({"texto": "cena", "hora": "21:00"})
    tools["recordar"].run({"texto": "café", "hora": "10:00"})
    assert tools["recordatorios"].run({}) == (
        "Tienes 2 recordatorios: 1) hoy a las 10:00: café; 2) hoy a las 21:00: cena."
    )


def test_list_when_empty(tmp_path):
    _, tools = _tools(tmp_path, _systemd())
    assert tools["recordatorios"].run({}) == "No tienes recordatorios pendientes."


def test_cancel_one_stops_its_timer_and_removes_it(tmp_path):
    run = FakeRun()
    store, tools = _tools(tmp_path, _systemd(run))
    tools["recordar"].run({"texto": "cena", "hora": "21:00"})
    tools["recordar"].run({"texto": "café", "hora": "10:00"})
    cafe = store.pending(NOW)[0]
    run.calls.clear()
    assert tools["cancelar_recordatorio"].run({"numero": 1}) == "Cancelado: café."
    assert run.calls == [
        ["/usr/bin/systemctl", "--user", "stop", f"savia-recordatorio-{cafe.id}.timer"]
    ]
    assert [r.text for r in store.pending(NOW)] == ["cena"]


def test_cancel_a_number_that_does_not_exist(tmp_path):
    _, tools = _tools(tmp_path, _systemd())
    assert "No hay" in tools["cancelar_recordatorio"].run({"numero": 3})
    assert "No hay" in tools["cancelar_recordatorio"].run({"numero": "x"})


def test_cancel_all_asks_first(tmp_path):
    store, tools = _tools(tmp_path, _systemd())
    tools["recordar"].run({"texto": "a", "hora": "10:00"})
    tools["recordar"].run({"texto": "b", "hora": "11:00"})
    pending = tools["cancelar_recordatorio"].run({"todos": True})
    assert isinstance(pending, Pending)
    assert pending.say == "Voy a cancelar tus 2 recordatorios. ¿Lo hago?"
    assert len(store.pending(NOW)) == 2  # nothing happened yet
    assert pending.run() == "Cancelados los 2 recordatorios."
    assert store.pending(NOW) == []


# --- T4: after a reboot, and while Savia is open -------------------------------------------


def test_resync_reschedules_future_reminders_whose_timer_is_gone(tmp_path):
    run = FakeRun()
    store, tools = _tools(tmp_path, _systemd(run))
    tools["recordar"].run({"texto": "a", "hora": "10:00"})
    tools["recordar"].run({"texto": "b", "hora": "11:00"})
    a, _ = store.pending(NOW)
    run.calls.clear()
    run.active = {f"savia-recordatorio-{a.id}.timer"}  # b's timer was lost in a reboot
    rec.resync(store, _systemd(run), NOW)
    scheduled = [c for c in run.calls if c[0].endswith("systemd-run")]
    assert len(scheduled) == 1 and scheduled[0][-1] == "b"


def test_due_reminders_not_on_systemd_are_shown_once_while_open(tmp_path):
    no_systemd = rec.SystemdScheduler(run=FakeRun(), which=lambda name: None)
    store, tools = _tools(tmp_path, no_systemd)
    tools["recordar"].run({"texto": "regar", "en_minutos": 5})
    later = datetime(2026, 12, 22, 9, 6)
    assert rec.take_due(store, later) == ["regar"]
    assert rec.take_due(store, later) == []


def test_reminders_left_to_systemd_are_not_shown_again(tmp_path):
    store, tools = _tools(tmp_path, _systemd())
    tools["recordar"].run({"texto": "regar", "en_minutos": 5})
    assert rec.take_due(store, datetime(2026, 12, 22, 9, 6)) == []
    assert store.pending(datetime(2026, 12, 22, 9, 6)) == []  # gone from the list once past


def test_the_database_is_private(tmp_path):
    import os
    import sys

    rec.Store(tmp_path / "recordatorios.db")
    if sys.platform != "win32":
        assert os.stat(tmp_path / "recordatorios.db").st_mode & 0o077 == 0


def test_the_notifier_prints_due_reminders_while_savia_is_open(tmp_path):
    import threading

    store = rec.Store(tmp_path / "recordatorios.db")
    store.add("regar", datetime(2026, 12, 22, 9, 5))
    shown, seen = [], threading.Event()

    def show(text):
        shown.append(text)
        seen.set()

    notifier = rec.Avisador(store, show, now=lambda: datetime(2026, 12, 22, 9, 6), interval=0.01)
    notifier.start()
    assert seen.wait(2)
    notifier.stop()
    assert shown == ["⏰ Recordatorio: regar"]
