# SPDX-License-Identifier: GPL-3.0-or-later
"""Download speech models from fixed, pinned sources and verify them.

- Whisper (faster-whisper format): Hugging Face repo pinned to a commit.
- Piper voice: fixed https URLs pinned to a repo commit, SHA-256 checked.
- WeSpeaker speaker model (owner voice check): fixed https URL pinned to a commit, SHA-256 checked.
- Language model (Gemma 4 E4B GGUF): fixed https URL pinned to a commit, SHA-256 checked; the
  download resumes where it stopped.
Files are written to a temporary ``.part`` file and renamed only after the hash matches.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
from huggingface_hub import snapshot_download

_CHUNK = 1024 * 64
_VOICE_MAX_BYTES = 150 * 1024 * 1024

# Systran/faster-whisper-<name> (MIT), commits looked up on 2026-12-15.
WHISPER_REVISIONS: dict[str, str] = {
    "tiny": "d90ca5fe260221311c53c58e660288d3deb8d356",
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
}
_WHISPER_SIZE_MB = {"tiny": 78, "base": 147, "small": 486}
_WHISPER_FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]

_PIPER_COMMIT = "58a8b9408e89ae616f72cdef2df05ebce43aa58d"  # rhasspy/piper-voices
_PIPER_BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{_PIPER_COMMIT}"


class ModelError(Exception):
    """A model could not be downloaded or did not match its expected hash."""


@dataclass(frozen=True)
class VoiceSpec:
    url_model: str
    sha256_model: str
    url_config: str
    sha256_config: str
    credit: str
    size_mb: int


VOICES: dict[str, VoiceSpec] = {
    "es_ES-davefx-medium": VoiceSpec(
        url_model=f"{_PIPER_BASE}/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
        sha256_model="d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
        url_config=f"{_PIPER_BASE}/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx.json",
        sha256_config="7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256",
        credit="Piper voice es_ES-davefx-medium (dataset licensed CC0), rhasspy/piper-voices",
        size_mb=63,
    ),
}
DEFAULT_VOICE = "es_ES-davefx-medium"


@dataclass(frozen=True)
class SpeakerSpec:
    url: str
    sha256: str
    size_mb: int


# Wespeaker/wespeaker-voxceleb-resnet34-LM (CC BY 4.0), commit looked up on 2026-12-20.
SPEAKER_MODEL = SpeakerSpec(
    url=(
        "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/"
        "f0c48c298fd835726c27956a5d617bad7115627e/voxceleb_resnet34_LM.onnx"
    ),
    sha256="7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068",
    size_mb=26,
)


@dataclass(frozen=True)
class LlmSpec:
    url: str
    sha256: str
    size_bytes: int


# unsloth/gemma-4-E4B-it-GGUF (Apache 2.0), commit and LFS hash looked up on 2026-12-20; the hash
# matches the copy that was downloaded by hand for the first tests.
LLM_MODEL = LlmSpec(
    url=(
        "https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/resolve/"
        "bfc15c382204943c3a8fff0c750b94ae2364d7a3/gemma-4-E4B-it-Q4_K_M.gguf"
    ),
    sha256="85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87",
    size_bytes=4_977_171_584,
)
LLM_NAME = "gemma-4-E4B-it"
_DISK_MARGIN = 512 * 1024 * 1024

SPEAKER_CREDIT = (
    "WeSpeaker ResNet34-LM (Wespeaker/wespeaker-voxceleb-resnet34-LM), CC BY 4.0, "
    "by the WeNet community"
)


_MOUNTINFO = Path("/proc/self/mountinfo")
_MEMINFO = Path("/proc/meminfo")
_RAM_MARGIN = 2 * 1024**3  # left for the desktop and for running the model
_RAM_FS = {"tmpfs", "ramfs"}


def _mounts(mountinfo: Path) -> list[tuple[str, str, str]]:
    """(mount point, filesystem type, super options) of every mount, from /proc mountinfo."""
    mounts = []
    for line in mountinfo.read_text(encoding="utf-8").splitlines():
        head, sep, tail = line.partition(" - ")
        fields, rest = head.split(), tail.split()
        if sep and len(fields) >= 5 and len(rest) >= 2:
            point = fields[4].replace("\\040", " ")
            mounts.append((point, rest[0], rest[2] if len(rest) > 2 else ""))
    return mounts


def _mount_of(path: str, mounts: list[tuple[str, str, str]]) -> tuple[str, str, str] | None:
    """The mount holding ``path``: the longest mount point that is ``path`` or a parent of it."""
    best = None
    for mount in mounts:
        point = mount[0]
        inside = path == point or path.startswith(point.rstrip("/") + "/")
        if inside and (best is None or len(point) >= len(best[0])):
            best = mount
    return best


def in_ram(folder: Path, mountinfo: Path | None = None) -> bool:
    """True if ``folder`` is stored in memory (tmpfs, or an overlay written to tmpfs: live ISO)."""
    try:
        mounts = _mounts(mountinfo or _MOUNTINFO)
    except OSError:
        return False  # no /proc: Windows or macOS
    mount = _mount_of(str(folder.resolve()), mounts)
    if mount is None:
        return False
    if mount[1] in _RAM_FS:
        return True
    if mount[1] != "overlay":
        return False
    options = dict(o.partition("=")[::2] for o in mount[2].split(","))
    upper = options.get("upperdir")
    if not upper:
        return False  # read-only overlay
    holder = _mount_of(upper, mounts)
    # An upper layer hidden under the overlay itself (mounted before switch_root): assume RAM.
    return holder is None or holder == mount or holder[1] in _RAM_FS


def _ram_available() -> int:
    for line in _MEMINFO.read_text(encoding="utf-8").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def ram_warning(folder: Path) -> str:
    """A note to show before offering a download in a live session, or ''."""
    if not in_ram(folder):
        return ""
    return (
        "Ojo: esta sesión guarda los datos en la memoria (RAM), no en el disco (sesión en vivo). "
        "Lo que descargues ocupa RAM y se pierde al apagar."
    )


def _require_space(folder: Path, missing: int) -> None:
    """Refuse a download that would leave less than the margin free (a live session is in RAM)."""
    folder.mkdir(parents=True, exist_ok=True)
    if in_ram(folder):
        try:
            free = min(shutil.disk_usage(folder).free, _ram_available())
        except (OSError, ValueError):
            free = 0
        if free < missing + _RAM_MARGIN:
            raise ModelError(
                "Esta sesión guarda los modelos en la RAM y no quedaría memoria para el sistema: "
                f"hacen falta unos {(missing + _RAM_MARGIN) / 1e9:.1f} GB de RAM libre y hay "
                f"{free / 1e9:.1f}. Instala el sistema en el disco o usa un equipo con más memoria."
            )
        return
    if shutil.disk_usage(folder).free < missing + _DISK_MARGIN:
        need = (missing + _DISK_MARGIN) / 1e9
        raise ModelError(f"Hacen falta unos {need:.1f} GB libres en {folder} para el modelo.")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_file(
    url: str,
    dest: Path,
    sha256: str,
    *,
    max_bytes: int,
    client: httpx.Client | None = None,
    resume: bool = False,
    progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Return ``dest``, downloading it first if missing or corrupt. Raises ModelError.

    With ``resume`` a cut download leaves its ``.part`` file, and the next call asks the server
    only for the missing bytes. ``progress(done, max_bytes)`` is called after every chunk.
    """
    if not url.startswith("https://"):
        raise ModelError("Solo se descargan modelos por https.")
    if dest.exists():
        if _sha256_file(dest) == sha256:
            return dest
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    start = part.stat().st_size if resume and part.exists() else 0
    if start > max_bytes:
        part.unlink()
        start = 0
    keep_part = resume
    http = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        digest = hashlib.sha256()
        headers = {"Range": f"bytes={start}-"} if start else {}
        with http.stream("GET", url, headers=headers) as response:
            if start and response.status_code == 416:
                keep_part = False
                raise ModelError("La descarga a medias no encaja; vuelve a intentarlo.")
            response.raise_for_status()
            if response.url.scheme != "https":
                raise ModelError("La descarga se redirigió a una dirección que no es https.")
            size = 0
            mode = "wb"
            if start and response.status_code == 206:
                size = start
                mode = "ab"
                with part.open("rb") as done:
                    for chunk in iter(lambda: done.read(_CHUNK), b""):
                        digest.update(chunk)
            with part.open(mode) as handle:
                for chunk in response.iter_bytes(_CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        keep_part = False
                        raise ModelError(
                            "El modelo es más grande de lo esperado; descarga cancelada."
                        )
                    digest.update(chunk)
                    handle.write(chunk)
                    if progress is not None:
                        progress(size, max_bytes)
        if digest.hexdigest() != sha256:
            keep_part = False
            raise ModelError("El modelo descargado no coincide con su hash; se descarta.")
        os.replace(part, dest)
        return dest
    except httpx.HTTPError as exc:
        raise ModelError(f"No he podido descargar el modelo ({type(exc).__name__}).") from None
    finally:
        if not keep_part:
            part.unlink(missing_ok=True)
        if client is None:
            http.close()


def whisper_ready(name: str, models_dir: Path) -> bool:
    return (models_dir / f"whisper-{name}" / "model.bin").is_file()


def voice_ready(name: str, models_dir: Path) -> bool:
    """True if both voice files are present and match their pinned hashes."""
    spec = VOICES.get(name)
    if spec is None:
        return False
    for url, expected in (
        (spec.url_model, spec.sha256_model),
        (spec.url_config, spec.sha256_config),
    ):
        path = models_dir / url.rsplit("/", 1)[-1]
        if not path.is_file() or _sha256_file(path) != expected:
            return False
    return True


def ensure_voice(name: str, models_dir: Path, client: httpx.Client | None = None) -> Path:
    """Download (if needed) a Piper voice and return the path of its .onnx file."""
    spec = VOICES.get(name)
    if spec is None:
        raise ModelError(f"No conozco la voz «{name}».")
    model_path = models_dir / spec.url_model.rsplit("/", 1)[-1]
    config_path = models_dir / spec.url_config.rsplit("/", 1)[-1]
    if not model_path.exists():
        _require_space(models_dir, spec.size_mb * 1024 * 1024)
    ensure_file(
        spec.url_config, config_path, spec.sha256_config, max_bytes=1024 * 1024, client=client
    )
    return ensure_file(
        spec.url_model, model_path, spec.sha256_model, max_bytes=_VOICE_MAX_BYTES, client=client
    )


def speaker_path(models_dir: Path) -> Path:
    return models_dir / SPEAKER_MODEL.url.rsplit("/", 1)[-1]


def speaker_ready(models_dir: Path) -> bool:
    path = speaker_path(models_dir)
    return path.is_file() and _sha256_file(path) == SPEAKER_MODEL.sha256


def ensure_speaker(models_dir: Path, client: httpx.Client | None = None) -> Path:
    """Download (if needed) the speaker model and return its path."""
    if not speaker_path(models_dir).exists():
        _require_space(models_dir, SPEAKER_MODEL.size_mb * 1024 * 1024)
    return ensure_file(
        SPEAKER_MODEL.url,
        speaker_path(models_dir),
        SPEAKER_MODEL.sha256,
        max_bytes=(SPEAKER_MODEL.size_mb + 4) * 1024 * 1024,
        client=client,
    )


def llm_path(models_dir: Path) -> Path:
    return models_dir / "llm" / LLM_MODEL.url.rsplit("/", 1)[-1]


def ensure_llm(
    models_dir: Path,
    client: httpx.Client | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Download (if needed, resuming a cut download) the language model and return its path."""
    path = llm_path(models_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if not path.exists():
        _require_space(path.parent, LLM_MODEL.size_bytes - have)
    return ensure_file(
        LLM_MODEL.url,
        path,
        LLM_MODEL.sha256,
        max_bytes=LLM_MODEL.size_bytes,
        client=client,
        resume=True,
        progress=progress,
    )


def ensure_whisper(name: str, models_dir: Path) -> Path:
    """Download (if needed) a Whisper model pinned to a commit; return its directory."""
    revision = WHISPER_REVISIONS.get(name)
    if revision is None:
        raise ModelError(f"No conozco el modelo Whisper «{name}».")
    target = models_dir / f"whisper-{name}"
    if not whisper_ready(name, models_dir):
        _require_space(models_dir, _WHISPER_SIZE_MB.get(name, 0) * 1024 * 1024)
    try:
        snapshot_download(
            repo_id=f"Systran/faster-whisper-{name}",
            revision=revision,
            local_dir=target,
            allow_patterns=_WHISPER_FILES,
        )
    except (OSError, ValueError) as exc:
        raise ModelError(
            f"No he podido descargar el modelo Whisper ({type(exc).__name__})."
        ) from None
    return target


def describe_download(kind: str, name: str) -> str:
    if kind == "whisper":
        size = _WHISPER_SIZE_MB.get(name, 0)
        return (
            f"Modelo de reconocimiento de voz Whisper «{name}» (MIT), de huggingface.co "
            f"(Systran/faster-whisper-{name}), unos {size} MB."
        )
    if kind == "voice":
        spec = VOICES[name]
        return (
            f"Voz «{name}» de Piper, de huggingface.co (rhasspy/piper-voices), "
            f"unos {spec.size_mb} MB. {spec.credit}."
        )
    if kind == "speaker":
        return (
            f"Modelo para reconocer tu voz, de huggingface.co, unos {SPEAKER_MODEL.size_mb} MB. "
            f"{SPEAKER_CREDIT}."
        )
    if kind == "llm":
        size = f"{LLM_MODEL.size_bytes / 1e9:.1f}".replace(".", ",")
        return (
            f"Modelo de lenguaje Gemma 4 E4B (Google DeepMind, licencia Apache 2.0), de "
            f"huggingface.co (unsloth/gemma-4-E4B-it-GGUF), unos {size} GB. Si la descarga se "
            "corta, la próxima vez sigue donde se quedó."
        )
    raise ValueError(kind)
