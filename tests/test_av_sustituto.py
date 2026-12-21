# SPDX-License-Identifier: GPL-3.0-or-later
"""The av stand-in shipped in the NaranjOS package instead of the PyAV wheel (no FFmpeg)."""

from __future__ import annotations

import subprocess  # nosec B404 - runs this same Python with fixed arguments
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDIN = ROOT / "naranjos"


def _run(code: str) -> subprocess.CompletedProcess[str]:
    # -I ignores the environment; the stand-in goes first on sys.path, like in the package.
    prog = f"import sys; sys.path.insert(0, {str(STANDIN)!r})\n{code}"
    return subprocess.run(  # nosec B603
        [sys.executable, "-I", "-c", prog], capture_output=True, text=True, check=False
    )


def test_faster_whisper_imports_with_the_stand_in():
    r = _run(
        "import av, faster_whisper, faster_whisper.transcribe; print(av.__name__, av.__file__)"
    )
    assert r.returncode == 0, r.stderr
    assert str(STANDIN) in r.stdout  # the stand-in, not the real PyAV


def test_decoding_a_file_fails_with_a_clear_message():
    r = _run("import faster_whisper\nfaster_whisper.decode_audio('voz.wav')")
    assert r.returncode != 0
    assert "RuntimeError" in r.stderr and "NaranjOS" in r.stderr


def test_dunder_lookups_stay_attribute_errors():
    r = _run("import av\nassert not hasattr(av, '__wrapped__')\nprint('ok')")
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr
