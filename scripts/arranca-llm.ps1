# SPDX-License-Identifier: GPL-3.0-or-later
# Starts the local language-model server (llama.cpp) for the assistant. Stop it with Ctrl+C.
# Listens only on 127.0.0.1. Windows twin of arranca-llm.sh.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\arranca-llm.ps1 [-Model ruta] [-Port 8080] [-Threads 8] [-Server ruta\llama-server.exe]
# Not needed when [servidor] model_path is set in config.toml: then the assistant starts it itself.
param(
    [string]$Model = (Join-Path $env:APPDATA "asistente\models\llm\gemma-4-E4B-it-Q4_K_M.gguf"),
    [int]$Port = 8080,
    [int]$Threads = [Math]::Max(1, [int][Math]::Floor([Environment]::ProcessorCount / 2)),
    [string]$Server = "llama-server"
)
$ErrorActionPreference = "Stop"

$exe = Get-Command $Server -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $exe) {
    Write-Host "Falta llama-server. Descarga llama-<version>-bin-win-cpu-x64.zip de"
    Write-Host "https://github.com/ggml-org/llama.cpp/releases, descomprimelo y pasa -Server con la ruta de llama-server.exe."
    exit 1
}
if (-not (Test-Path -LiteralPath $Model -PathType Leaf)) {
    Write-Host "No encuentro el modelo: $Model"
    exit 1
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "El puerto $Port ya esta en uso (¿ya hay un servidor?)."
    exit 1
}

Write-Host "Servidor en http://127.0.0.1:$Port (Ctrl+C para parar)"
& $exe.Source -m $Model --host 127.0.0.1 --port $Port --jinja -c 8192 -t $Threads --no-webui
exit $LASTEXITCODE
