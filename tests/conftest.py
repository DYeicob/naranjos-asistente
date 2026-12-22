# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente import models


@pytest.fixture(autouse=True)
def _not_a_live_session(monkeypatch, tmp_path_factory):
    """tmp_path may sit on a tmpfs: tests see a normal disk unless they fake a live session."""
    monkeypatch.setattr(models, "_MOUNTINFO", tmp_path_factory.getbasetemp() / "no-mountinfo")
