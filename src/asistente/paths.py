# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the assistant keeps its local data (config, action log)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir(platform: str = sys.platform) -> Path:
    """Per-user data directory, created on first use (owner-only on POSIX)."""
    override = os.environ.get("ASISTENTE_HOME")
    if override:
        path = Path(override)
    elif platform == "win32":
        path = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "asistente"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
        path = Path(base) / "asistente"
    path.mkdir(parents=True, exist_ok=True)
    if platform != "win32":
        path.chmod(0o700)
    return path
