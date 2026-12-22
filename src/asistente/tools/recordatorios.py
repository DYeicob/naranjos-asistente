# SPDX-License-Identifier: GPL-3.0-or-later
"""Reminders: «avísame dentro de 20 minutos», «recuérdame llamar a mamá a las 18:00».

On Linux with a systemd user session the notice is a transient timer that runs notify-send, so
it arrives even with Savia closed. The text only ever travels as one argument after ``--``, with
environment expansion off (checked on systemd 261: ``$HOME``, ``${USER}``, ``%n`` and ``$(…)``
stay as typed). Elsewhere, or if systemd refuses, the reminder is kept and shown on screen while
Savia is open. Transient timers do not survive a reboot: ``resync`` schedules them again when
Savia starts. Times are parsed and answers written by code, never by the model.
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess  # nosec B404
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from asistente.confirm import Pending
from asistente.tools import Tool

MAX_TEXT = 500
_MAX_AHEAD = timedelta(days=365)
_FORMAT = "%Y-%m-%d %H:%M"
_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
_CLOCK = re.compile(r"(\d{1,2})[:.h](\d{2})")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})")
_BAD_TIME = "No entiendo la hora: dímela como 18:00, 2026-12-24 18:00 o en minutos."
_NO_TIME = "Dime cuándo: a una hora (18:00) o dentro de cuántos minutos."
_NOT_FOUND = "No hay ningún recordatorio con ese número. Pídeme la lista para verlos."
_NONE = "No tienes recordatorios pendientes."


@dataclass(frozen=True)
class Reminder:
    id: int
    text: str
    when: datetime
    system: bool  # left to systemd: Savia does not show it itself


class Store:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        if not self._path.exists():
            os.close(os.open(self._path, os.O_CREAT | os.O_WRONLY, 0o600))
        with self._connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS recordatorios "
                "(id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT, cuando TEXT, sistema INTEGER)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    def add(self, text: str, when: datetime) -> int:
        with self._connect() as con:
            cur = con.execute(
                "INSERT INTO recordatorios (texto, cuando, sistema) VALUES (?,?,0)",
                (text, when.strftime(_FORMAT)),
            )
            return int(cur.lastrowid or 0)

    def set_system(self, rid: int, system: bool) -> None:
        with self._connect() as con:
            con.execute("UPDATE recordatorios SET sistema=? WHERE id=?", (int(system), rid))

    def remove(self, rid: int) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM recordatorios WHERE id=?", (rid,))

    def pending(self, now: datetime) -> list[Reminder]:
        """Reminders still to come, by time. Past ones left to systemd are forgotten."""
        stamp = now.strftime(_FORMAT)
        with self._connect() as con:
            con.execute("DELETE FROM recordatorios WHERE sistema=1 AND cuando<=?", (stamp,))
            rows = con.execute(
                "SELECT id, texto, cuando, sistema FROM recordatorios WHERE cuando>? "
                "ORDER BY cuando, id",
                (stamp,),
            ).fetchall()
        return [_row(r) for r in rows]

    def due_unsent(self, now: datetime) -> list[Reminder]:
        with self._connect() as con:
            rows = con.execute(
                "SELECT id, texto, cuando, sistema FROM recordatorios "
                "WHERE sistema=0 AND cuando<=? ORDER BY cuando, id",
                (now.strftime(_FORMAT),),
            ).fetchall()
        return [_row(r) for r in rows]


def _row(r: tuple[Any, ...]) -> Reminder:
    return Reminder(int(r[0]), str(r[1]), datetime.strptime(r[2], _FORMAT), bool(r[3]))


class SystemdScheduler:
    """Transient systemd user timers that run notify-send. Every call is a fixed argv."""

    def __init__(
        self,
        run: Callable[..., Any] = subprocess.run,
        which: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self._run = run
        self._which = which

    @property
    def available(self) -> bool:
        return all(self._which(p) for p in ("systemd-run", "systemctl", "notify-send"))

    def _call(self, argv: list[str]) -> bool:
        try:
            done = self._run(argv, check=False, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def schedule(self, rid: int, when: datetime, text: str) -> bool:
        run, notify = self._which("systemd-run"), self._which("notify-send")
        if not (run and notify):
            return False
        return self._call(
            [
                run,
                "--user",
                f"--unit={_unit(rid)}",
                f"--on-calendar={when:%Y-%m-%d %H:%M:00}",
                "--timer-property=AccuracySec=1s",
                "--expand-environment=no",
                "--collect",
                "--quiet",
                "--",
                notify,
                "--app-name=Savia",
                "--",
                "Savia",
                text,
            ]
        )

    def cancel(self, rid: int) -> None:
        ctl = self._which("systemctl")
        if ctl:
            self._call([ctl, "--user", "stop", f"{_unit(rid)}.timer"])

    def is_scheduled(self, rid: int) -> bool:
        ctl = self._which("systemctl")
        return bool(ctl) and self._call([ctl, "--user", "is-active", f"{_unit(rid)}.timer"])


def _unit(rid: int) -> str:
    return f"savia-recordatorio-{rid}"


def parse_when(args: dict[str, Any], now: datetime) -> datetime | str:
    """When to remind, from ``hora`` (HH:MM or YYYY-MM-DD HH:MM) or ``en_minutos``."""
    if args.get("en_minutos") not in (None, ""):
        try:
            minutes = int(args["en_minutos"])
        except (TypeError, ValueError):
            return _BAD_TIME
        if not 0 < minutes <= _MAX_AHEAD.total_seconds() // 60:
            return _BAD_TIME
        return (now + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    hora = str(args.get("hora") or "").strip()
    if not hora:
        return _NO_TIME
    try:
        if m := _CLOCK.fullmatch(hora):
            when = datetime.combine(now.date(), datetime.min.time()).replace(
                hour=int(m[1]), minute=int(m[2])
            )
            return when if when > now else when + timedelta(days=1)
        if m := _DATE.fullmatch(hora):
            when = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]))
            return when if now < when <= now + _MAX_AHEAD else _BAD_TIME
    except ValueError:
        pass
    return _BAD_TIME


def describe(when: datetime, now: datetime) -> str:
    clock = f"a las {when.hour}:{when.minute:02d}"
    day: date = when.date()
    if day == now.date():
        return f"hoy {clock}"
    if day == now.date() + timedelta(days=1):
        return f"mañana {clock}"
    year = f" de {day.year}" if day.year != now.year else ""
    return f"el {day.day} de {_MONTHS[day.month - 1]}{year} {clock}"


def make_tools(
    store: Store,
    scheduler: SystemdScheduler | None,
    now: Callable[[], datetime] = datetime.now,
) -> list[Tool]:
    def recordar(args: dict[str, Any]) -> str:
        text = " ".join(str(args.get("texto") or "").split())[:MAX_TEXT]
        if not text:
            return "Dime qué te recuerdo y cuándo."
        t = now()
        when = parse_when(args, t)
        if isinstance(when, str):
            return when
        rid = store.add(text, when)
        said = describe(when, t)
        if scheduler is not None and scheduler.available and scheduler.schedule(rid, when, text):
            store.set_system(rid, True)
            return f"Te aviso {said}: {text}."
        return f"Lo apunto para {said}, pero solo te avisaré si estoy abierta: {text}."

    def listar(args: dict[str, Any]) -> str:
        t = now()
        items = store.pending(t)
        if not items:
            return _NONE
        lines = "; ".join(
            f"{i}) {describe(r.when, t)}: {r.text}" for i, r in enumerate(items, start=1)
        )
        noun = "recordatorio" if len(items) == 1 else "recordatorios"
        return f"Tienes {len(items)} {noun}: {lines}."

    def drop(item: Reminder) -> None:
        if item.system and scheduler is not None:
            scheduler.cancel(item.id)
        store.remove(item.id)

    def cancelar(args: dict[str, Any]) -> str | Pending:
        items = store.pending(now())
        if args.get("todos") is True:
            if not items:
                return _NONE

            def cancel_all() -> str:
                for item in items:
                    drop(item)
                return f"Cancelados los {len(items)} recordatorios."

            return Pending(
                say=f"Voy a cancelar tus {len(items)} recordatorios. ¿Lo hago?", run=cancel_all
            )
        try:
            number = int(args.get("numero"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return _NOT_FOUND
        if not 1 <= number <= len(items):
            return _NOT_FOUND
        item = items[number - 1]
        drop(item)
        return f"Cancelado: {item.text}."

    return [
        Tool(
            name="recordar",
            description=(
                "Programa un aviso. 'texto' es lo que hay que recordar; da 'hora' (HH:MM, o "
                "AAAA-MM-DD HH:MM) o 'en_minutos' (dentro de cuántos minutos)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "hora": {"type": "string"},
                    "en_minutos": {"type": "integer"},
                },
                "required": ["texto"],
            },
            run=recordar,
        ),
        Tool(
            name="recordatorios",
            description="Lista los recordatorios pendientes, numerados.",
            parameters={"type": "object", "properties": {}},
            run=listar,
        ),
        Tool(
            name="cancelar_recordatorio",
            description=(
                "Cancela un recordatorio por su 'numero' en la lista, o todos con 'todos': true."
            ),
            parameters={
                "type": "object",
                "properties": {"numero": {"type": "integer"}, "todos": {"type": "boolean"}},
            },
            run=cancelar,
        ),
    ]


def resync(store: Store, scheduler: SystemdScheduler, now: datetime) -> None:
    """Schedule again the future reminders whose timer is gone (after a reboot or logout)."""
    if not scheduler.available:
        return
    for item in store.pending(now):
        if item.system and scheduler.is_scheduled(item.id):
            continue
        store.set_system(item.id, scheduler.schedule(item.id, item.when, item.text))


def take_due(store: Store, now: datetime) -> list[str]:
    """Texts of due reminders that Savia must show itself; each is returned only once."""
    due = store.due_unsent(now)
    for item in due:
        store.remove(item.id)
    return [item.text for item in due]


class Avisador:
    """While Savia is open, shows the due reminders that systemd does not deliver."""

    def __init__(
        self,
        store: Store,
        show: Callable[[str], None],
        now: Callable[[], datetime] = datetime.now,
        interval: float = 15.0,
    ) -> None:
        self._store, self._show, self._now, self._interval = store, show, now, interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="savia-avisador", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                for text in take_due(self._store, self._now()):
                    self._show(f"⏰ Recordatorio: {text}")
            except sqlite3.Error:
                pass  # a busy or broken database must not stop the conversation
            self._stop.wait(self._interval)
