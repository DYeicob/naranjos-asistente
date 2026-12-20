#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Starts the local language-model server (llama.cpp) for the assistant. Stop it with Ctrl-C.
# Listens only on 127.0.0.1. Override with MODEL=..., PORT=..., THREADS=....
set -euo pipefail

MODEL="${MODEL:-$HOME/.local/share/asistente/models/llm/gemma-4-E4B-it-Q4_K_M.gguf}"
PORT="${PORT:-8080}"
THREADS="${THREADS:-16}"

command -v llama-server >/dev/null || { echo "Falta llama-server (zumo exprime -i llama.cpp)."; exit 1; }
[ -f "$MODEL" ] || { echo "No encuentro el modelo: $MODEL"; exit 1; }
if ss -ltn | grep -q ":$PORT "; then echo "El puerto $PORT ya está en uso (¿ya hay un servidor?)."; exit 1; fi

echo "Servidor en http://127.0.0.1:$PORT (Ctrl-C para parar)"
exec llama-server -m "$MODEL" --host 127.0.0.1 --port "$PORT" --jinja -c 8192 -t "$THREADS" --no-webui
