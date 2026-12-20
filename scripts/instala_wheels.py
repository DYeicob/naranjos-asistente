#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install wheels into a folder without pip: check each SHA-256, unzip, place the .data folders.

The NaranjOS recipe (naranjos-asistente) uses it because the build machine has no pip. It covers
what the assistant's wheels need: ``<name>.data/purelib`` and ``platlib`` go into the target;
scripts, headers and data are left out (the package ships its own launcher). Every wheel is
checked before anything is written, and no file may land outside the target.

Usage: python3 -I instala_wheels.py LIST WHEEL_DIR TARGET   (LIST: "<file> <sha256>" per line)
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath

_CHUNK = 1024 * 1024


class InstallError(Exception):
    """A wheel is missing, does not match its hash, or would write outside the target."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe(member: str) -> PurePosixPath:
    rel = PurePosixPath(member)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or "\\" in member:
        raise InstallError(f"ruta peligrosa dentro de la wheel: {member}")
    return rel


def _destination(rel: PurePosixPath) -> PurePosixPath | None:
    """Where a wheel member goes inside the target, or None if it is not installed."""
    if rel.parts[0].endswith(".data"):
        if len(rel.parts) >= 3 and rel.parts[1] in ("purelib", "platlib"):
            return PurePosixPath(*rel.parts[2:])
        return None
    return rel


def _checked(listing: Path, wheel_dir: Path) -> list[Path]:
    wheels = []
    for line in listing.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, digest = line.split()
        path = wheel_dir / name
        if not path.is_file():
            raise InstallError(f"Falta la wheel {name}")
        if _sha256(path) != digest:
            raise InstallError(f"La wheel {name} no coincide con su hash")
        wheels.append(path)
    return wheels


def install(listing: Path, wheel_dir: Path, target: Path) -> None:
    wheels = _checked(listing, wheel_dir)
    target.mkdir(parents=True, exist_ok=True)
    for path in wheels:
        with zipfile.ZipFile(path) as zf:
            members = [
                (info, _destination(_safe(info.filename)))
                for info in zf.infolist()
                if not info.is_dir()
            ]
            for info, rel in members:
                if rel is None:
                    continue
                dest = target.joinpath(*rel.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
                executable = (info.external_attr >> 16) & 0o111
                dest.chmod(0o755 if executable else 0o644)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    try:
        install(Path(argv[0]), Path(argv[1]), Path(argv[2]))
    except (InstallError, OSError, zipfile.BadZipFile) as exc:
        print(f"instala_wheels: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
