# SPDX-License-Identifier: GPL-3.0-or-later
import sqlite3

from asistente.actionlog import ActionLog
from asistente.paths import data_dir


def test_log_redacts_args_and_result(tmp_path):
    db = tmp_path / "a.db"
    log = ActionLog(db)
    log.log(
        "tool",
        {"clave": "sk-or-v1-abcdefghijklmnopqrstuvwx"},
        "contraseña: hunter2",
    )
    raw = repr(sqlite3.connect(db).execute("SELECT * FROM actions").fetchall())
    assert "sk-or-v1" not in raw
    assert "hunter2" not in raw
    assert "[oculto]" in raw


def test_recent_returns_newest_first(tmp_path):
    log = ActionLog(tmp_path / "a.db")
    log.log("uno", {}, "r1")
    log.log("dos", {}, "r2")
    rows = log.recent()
    assert [r["tool"] for r in rows] == ["dos", "uno"]
    assert set(rows[0]) == {"ts", "tool", "args", "result"}


def test_log_truncates_to_500_chars(tmp_path):
    log = ActionLog(tmp_path / "a.db")
    log.log("t", {}, "x" * 2000)
    assert len(log.recent()[0]["result"]) == 500


def test_data_dir_honours_env(tmp_path, monkeypatch):
    target = tmp_path / "casa"
    monkeypatch.setenv("ASISTENTE_HOME", str(target))
    assert data_dir() == target
    assert target.is_dir()
