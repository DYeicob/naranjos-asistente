# SPDX-License-Identifier: GPL-3.0-or-later
"""Stand-in for PyAV in the NaranjOS package of naranjos-asistente.

faster-whisper imports ``av`` when it loads, but only uses it to decode audio *files*. The
assistant always hands Whisper audio already in memory (a numpy array), so the PyAV wheel and
the FFmpeg, x264 and x265 builds it bundles are left out of the NaranjOS package. Importing this
module works; using any part of it fails with a clear message.
"""

from __future__ import annotations


def __getattr__(name: str) -> object:
    if name.startswith("__") and name.endswith("__"):
        raise AttributeError(name)
    raise RuntimeError(
        f"av.{name}: el paquete de NaranjOS no trae PyAV (FFmpeg), así que no puedo decodificar "
        "ficheros de audio. El asistente no lo necesita: transcribe el audio en memoria."
    )
