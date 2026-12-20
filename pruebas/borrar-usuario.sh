#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Borra el usuario "prueba" y todo su /home (modelos descargados incluidos).
# Uso (lo ejecutas tú):  sudo bash pruebas/borrar-usuario.sh
set -euo pipefail

U=prueba
[ "$(id -u)" -eq 0 ] || { echo "Ejecútalo con sudo."; exit 1; }
id "$U" >/dev/null 2>&1 || { echo "No existe el usuario $U."; exit 1; }
read -r -p "Esto borra el usuario $U y todo /home/$U. Escribe BORRAR para seguir: " ok
[ "$ok" = "BORRAR" ] || { echo "Cancelado."; exit 1; }
loginctl terminate-user "$U" 2>/dev/null || true
userdel -r "$U"
echo "Hecho."
