# SPDX-License-Identifier: GPL-3.0-or-later
"""Hardware check for voice mode (run it only as the throw-away test user).

  PYTHONPATH=src uv run python pruebas/probar_audio.py calibrar [DEVICE]   # microphone levels
  PYTHONPATH=src uv run python pruebas/probar_audio.py eco [DEVICE]        # mic -> Whisper -> Piper -> speaker

DEVICE is an input device index or name from sounddevice (default: the system default).

No language model is involved: "eco" just repeats what Whisper understood.
"""

from __future__ import annotations

import sys

import numpy as np

from asistente import audio
from asistente.audio import BLOCK_FRAMES
from asistente.config import Config, VozConfig
from asistente.voice_cli import build_voice_deps, run_voice

RATE = 16000
CURRENT_THRESHOLD = 0.015


def _levels(sd, seconds: float, device) -> np.ndarray:
    out = []
    with sd.InputStream(
        samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK_FRAMES, device=device
    ) as stream:
        for _ in range(int(seconds * RATE / BLOCK_FRAMES)):
            data, _overflowed = stream.read(BLOCK_FRAMES)
            out.append(float(np.sqrt(np.mean(np.square(data)))))
    return np.array(out)


def calibrar(device) -> int:
    sd = audio._import_sounddevice()
    input("Pulsa Enter y quédate EN SILENCIO 4 segundos… ")
    quiet = _levels(sd, 4, device)
    input("Pulsa Enter y HABLA con normalidad 4 segundos… ")
    speech = _levels(sd, 4, device)
    noise_top = float(np.percentile(quiet, 99))
    voice_low = float(np.percentile(speech, 30))
    print(f"Silencio: mediana {np.median(quiet):.4f}, p99 {noise_top:.4f}")
    print(f"Voz:      p30 {voice_low:.4f}, mediana {np.median(speech):.4f}")
    print(f"Umbral actual del programa: {CURRENT_THRESHOLD}")
    if voice_low > noise_top:
        print(f"Umbral sugerido: {(noise_top * voice_low) ** 0.5:.4f}")
    else:
        print("La voz y el ruido se solapan: acércate al micrófono o reduce el ruido de fondo.")
    return 0


class _Echo:
    def reply(self, text: str) -> str:
        return f"Has dicho: {text}"


def eco(device) -> int:
    cfg = Config(backend="ollama", model="-", base_url="-", voz=VozConfig(input_device=device))
    deps = build_voice_deps(cfg, input, print)
    if deps is None:
        return 2
    return run_voice(_Echo(), deps.audio_in, deps.transcriber, deps.voice, deps.audio_out)


def main(argv: list[str]) -> int:
    commands = {"calibrar": calibrar, "eco": eco}
    if len(argv) not in (2, 3) or argv[1] not in commands:
        print(__doc__)
        return 2
    device = None
    if len(argv) == 3:
        device = int(argv[2]) if argv[2].isdigit() else argv[2]
    try:
        return commands[argv[1]](device)
    except audio.AudioError as exc:
        print(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
