#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the NaranjOS recipe (PKGBUILD) of naranjos-asistente from uv.lock.

Every runtime dependency becomes one official wheel in ``source=()``, pinned to the SHA-256 that
uv.lock records, chosen for CPython 3.14 on x86_64 with glibc 2.44 or older (NaranjOS). It fails
if a dependency has no such wheel. Run it after changing dependencies:

    uv run python scripts/receta_naranjos.py --out PKGBUILD

The release tarball's hash is left as a placeholder unless given: the NaranjOS recipe generator
fills it in on the first download (trust on first use), like the rest of its recipes.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from packaging.markers import Marker
from packaging.tags import Tag, compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
PYTHON = (3, 14)
GLIBC_MINOR = 44  # NaranjOS: glibc 2.44
TARBALL_URL = "https://github.com/DYeicob/naranjos-asistente/archive/refs/tags/v$pkgver.tar.gz"
TARBALL_PLACEHOLDER = "@@HUELLA_TARBALL@@"
ENV = {
    "python_version": "3.14",
    "python_full_version": "3.14.0",
    "implementation_name": "cpython",
    "platform_python_implementation": "CPython",
    "sys_platform": "linux",
    "platform_system": "Linux",
    "platform_machine": "x86_64",
    "os_name": "posix",
    "extra": "",
}

# Left out of the NaranjOS package. av: faster-whisper needs PyAV only to decode audio files, and
# its wheel bundles FFmpeg, x264 and x265 (GPL); naranjos/av is shipped in its place.
LEFT_OUT = {"av"}


class RecipeError(Exception):
    """The recipe cannot be written; the message says which dependency is the problem."""


def target_tags() -> list[Tag]:
    """Wheel tags NaranjOS accepts, best first (CPython ABI, then abi3, then pure Python)."""
    platforms = [f"manylinux_2_{minor}_x86_64" for minor in range(GLIBC_MINOR, 4, -1)]
    platforms += ["manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64"]
    tags = list(cpython_tags(PYTHON, abis=["cp314"], platforms=platforms))
    tags += list(compatible_tags(PYTHON, interpreter="cp314", platforms=platforms))
    return tags


def _applies(marker: str | None) -> bool:
    return marker is None or Marker(marker).evaluate(ENV)


def runtime_packages(lock: dict, root: str) -> list[dict]:
    """The lock entries the project needs at run time on NaranjOS (no dev tools)."""
    by_name: dict[str, list[dict]] = {}
    for entry in lock["package"]:
        by_name.setdefault(entry["name"], []).append(entry)
    queue = list(by_name[root][0].get("dependencies", []))
    found: dict[tuple[str, str], dict] = {}
    while queue:
        dep = queue.pop()
        if not _applies(dep.get("marker")) or dep["name"] in LEFT_OUT:
            continue
        candidates = by_name[dep["name"]]
        if "version" in dep:
            candidates = [c for c in candidates if c["version"] == dep["version"]]
        elif len(candidates) > 1:
            candidates = [
                c for c in candidates if any(_applies(m) for m in c.get("resolution-markers", []))
            ]
        if len(candidates) != 1:
            raise RecipeError(f"No sé qué versión de {dep['name']} usar")
        entry = candidates[0]
        key = (entry["name"], entry["version"])
        if key in found:
            continue
        found[key] = entry
        queue.extend(entry.get("dependencies", []))
        for extra in dep.get("extra", []):
            queue.extend(entry.get("optional-dependencies", {}).get(extra, []))
    return sorted(found.values(), key=lambda e: e["name"])


def pick_wheel(entry: dict, tags: list[Tag]) -> dict:
    """The best wheel of a lock entry for NaranjOS: filename, url and sha256."""
    rank = {tag: i for i, tag in enumerate(tags)}
    best: tuple[int, dict] | None = None
    for wheel in entry.get("wheels", []):
        filename = wheel["url"].rsplit("/", 1)[-1]
        found = [rank[t] for t in parse_wheel_filename(filename)[3] if t in rank]
        if found and (best is None or min(found) < best[0]):
            algo, _, digest = wheel["hash"].partition(":")
            if algo != "sha256" or len(digest) != 64:
                raise RecipeError(f"{entry['name']} {entry['version']}: hash raro en uv.lock")
            best = (min(found), {"filename": filename, "url": wheel["url"], "sha256": digest})
    if best is None:
        raise RecipeError(
            f"{entry['name']} {entry['version']} no tiene wheel para CPython 3.14 en x86_64 "
            f"con glibc 2.{GLIBC_MINOR} o anterior"
        )
    return best[1]


def render(pkgver: str, wheels: list[dict], tarball_url: str, tarball_sha256: str) -> str:
    sources = "\n".join(f"        '{w['url']}'" for w in wheels)
    noextract = " ".join(f"'{w['filename']}'" for w in wheels)
    sums = "\n".join(f"            '{w['sha256']}'" for w in wheels)
    listing = "\n".join(f"{w['filename']} {w['sha256']}" for w in wheels)
    return f"""# Receta de NaranjOS — naranjos-asistente (la escribe scripts/receta_naranjos.py del propio
# asistente a partir de uv.lock: no la edites a mano). Wheels oficiales de PyPI, fijadas por el
# sha256 de uv.lock, para CPython 3.14 en x86_64 (glibc 2.44); se instalan sin pip ni red con
# scripts/instala_wheels.py en /usr/lib/naranjos-asistente. PyAV (FFmpeg) no va: naranjos/av lo
# sustituye (ver NOTICE). Ningún modelo va en el paquete: se descargan al usarlos, preguntando antes.
pkgname=naranjos-asistente
pkgver={pkgver}
pkgrel=1
pkgdesc='Savia, el asistente de voz local de NaranjOS: llama.cpp, Whisper y Piper, todo en tu equipo'
arch=('x86_64')
url='https://github.com/DYeicob/naranjos-asistente'
license=('GPL-3.0-or-later')
# El entorno solo vale para Python 3.14: al pasar a 3.15 hay que regenerar la receta.
depends=('python>=3.14' 'python<3.15' 'llama.cpp' 'portaudio' 'foot')
# Savia works without these; when one is missing it says which package to install.
optdepends=('libnotify: avisos de los recordatorios con Savia cerrada'
            'wireplumber: «sube el volumen», «silencio»'
            'playerctl: «pausa», «siguiente»'
            'brightnessctl: «brillo al 60»'
            'gtk3: «abre <app>» con un .desktop')
options=('!strip' '!debug')
source=("naranjos-asistente-$pkgver.tar.gz::{tarball_url}"
{sources})
noextract=({noextract})
sha256sums=('{tarball_sha256}'
{sums})

package() {{
  local dir=/usr/lib/naranjos-asistente
  local site="$pkgdir$dir/site-packages"
  cd "$srcdir/naranjos-asistente-$pkgver"
  cat > "$srcdir/wheels.txt" << 'NARANJOS_WHEELS'
{listing}
NARANJOS_WHEELS
  python3 -I scripts/instala_wheels.py "$srcdir/wheels.txt" "$srcdir" "$site"
  cp -r src/asistente "$site/"
  cp -r naranjos/av "$site/"
  python3 -I -m compileall -q -j 0 -s "$pkgdir" -p / "$site"
  install -Dm755 naranjos/naranjos-asistente "$pkgdir/usr/bin/naranjos-asistente"
  ln -s naranjos-asistente "$pkgdir/usr/bin/savia"
  install -Dm644 naranjos/naranjos-asistente.desktop \\
    "$pkgdir/usr/share/applications/naranjos-asistente.desktop"
  install -Dm644 naranjos/savia-icono.svg \\
    "$pkgdir/usr/share/icons/hicolor/scalable/apps/naranjos-asistente.svg"
  install -Dm644 naranjos/iconos/naranjos-asistente-48.png \\
    "$pkgdir/usr/share/icons/hicolor/48x48/apps/naranjos-asistente.png"
  install -Dm644 naranjos/iconos/naranjos-asistente-128.png \\
    "$pkgdir/usr/share/icons/hicolor/128x128/apps/naranjos-asistente.png"
  install -Dm644 naranjos/iconos/naranjos-asistente-256.png \\
    "$pkgdir/usr/share/icons/hicolor/256x256/apps/naranjos-asistente.png"
  install -Dm644 naranjos/asistente.lua "$pkgdir/usr/share/naranjos/hypr/asistente.lua"
  install -Dm644 LICENSE NOTICE -t "$pkgdir/usr/share/licenses/$pkgname/"
}}
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lock", type=Path, default=ROOT / "uv.lock")
    parser.add_argument("--tarball-url", default=TARBALL_URL)
    parser.add_argument("--tarball-sha256", default=TARBALL_PLACEHOLDER)
    parser.add_argument("--out", type=Path, help="fichero de salida (por defecto, la pantalla)")
    args = parser.parse_args(argv)
    lock = tomllib.loads(args.lock.read_text(encoding="utf-8"))
    project = tomllib.loads((args.lock.parent / "pyproject.toml").read_text(encoding="utf-8"))
    tags = target_tags()
    try:
        wheels = [pick_wheel(e, tags) for e in runtime_packages(lock, project["project"]["name"])]
    except RecipeError as exc:
        print(f"receta_naranjos: {exc}", file=sys.stderr)
        return 1
    text = render(project["project"]["version"], wheels, args.tarball_url, args.tarball_sha256)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
