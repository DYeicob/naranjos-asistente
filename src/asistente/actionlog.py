# SPDX-License-Identifier: GPL-3.0-or-later
"""Local log of every tool action. Only redacted text is ever written."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from asistente.redact import redact

_MAX_FIELD = 500
_KEEP_ROWS = 5000


class ActionLog:
    def __init__(self, db_path: Path) -> None:
        self._path = Path(db_path)
        self._lock = threading.Lock()
        with self._connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS actions (ts REAL, tool TEXT, args TEXT, result TEXT)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    def log(self, tool: str, args: dict[str, Any], result: str) -> None:
        row = (
            time.time(),
            redact(tool)[:_MAX_FIELD],
            redact(json.dumps(args, ensure_ascii=False, default=str))[:_MAX_FIELD],
            redact(str(result))[:_MAX_FIELD],
        )
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO actions VALUES (?,?,?,?)", row)
            con.execute(
                "DELETE FROM actions WHERE rowid <= (SELECT MAX(rowid) - ? FROM actions)",
                (_KEEP_ROWS,),
            )

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as con:
            rows = con.execute(
                "SELECT ts, tool, args, result FROM actions ORDER BY rowid DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        return [dict(zip(("ts", "tool", "args", "result"), r, strict=True)) for r in rows]
