#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Crea un usuario desechable "prueba" para probar el asistente de voz lejos de tu cuenta.
# Uso (lo ejecutas tú):  sudo bash pruebas/preparar-usuario.sh
# La contraseña de "prueba" la escribes tú cuando passwd la pida. Nada se instala fuera de /home/prueba.
set -euo pipefail

U=prueba
SRC=$(cd "$(dirname "$0")/.." && pwd)

[ "$(id -u)" -eq 0 ] || { echo "Ejecútalo con sudo."; exit 1; }
if id "$U" >/dev/null 2>&1; then echo "El usuario $U ya existe; no toco nada."; exit 1; fi

useradd -m -s /bin/bash -G audio "$U"
chmod 700 "/home/$U"
echo "Elige una contraseña para $U:"
passwd "$U"

install -d -o "$U" -g "$U" "/home/$U/asistente"
# Only the files git tracks: nothing else in the folder (other projects, caches, .venv) is copied.
git -C "$SRC" ls-files -z | tar -C "$SRC" --null -T - -cf - \
  | sudo -u "$U" tar -C "/home/$U/asistente" -xf -

# uv por usuario (desde PyPI) y dependencias con las versiones y hashes de uv.lock
sudo -u "$U" -H bash -c 'cd ~ && python3 -m venv uvenv && uvenv/bin/pip install --quiet uv \
  && cd asistente && ~/uvenv/bin/uv sync --frozen'

echo "Listo. Ahora lee pruebas/LEEME.md (sección 2) para entrar como $U."
