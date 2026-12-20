# Prueba de voz con micrófono real

Se hace en un usuario desechable (`prueba`), con claves desechables, como pide `CLAUDE.md`.
Nada de esto se ha ejecutado todavía: los scripts los lanzas tú.

## 1. Crear el usuario
```bash
sudo bash pruebas/preparar-usuario.sh
```
Crea `prueba` (grupo `audio`, `/home/prueba` en modo 700), te pide su contraseña, copia el
proyecto sin `.git` ni `.venv` y ejecuta `uv sync --frozen` (versiones y hashes de `uv.lock`).

## 2. Entrar como `prueba`
Opciones: `Ctrl+Alt+F3` y entrar en esa consola, o `sudo machinectl shell prueba@`.
El micrófono por PipeWire solo lo ve una sesión de usuario con su propio PipeWire; si en la
consola no aparece `pipewire` entre los dispositivos, cierra sesión y entra como `prueba` desde
`tuigreet`.

## 3. Pruebas, de menos a más riesgo
Dentro de `~/asistente`, con `export PATH=$HOME/uvenv/bin:$PATH`:

1. **Dispositivos:** `PYTHONPATH=src uv run python -c "import sounddevice as sd; print(sd.query_devices())"`
2. **Niveles del micrófono:** `PYTHONPATH=src uv run python pruebas/probar_audio.py calibrar`
   Anota el umbral sugerido; el de fábrica es 0.015 (`UtteranceDetector.threshold`).
3. **Eco (sin modelo de lenguaje):** `PYTHONPATH=src uv run python pruebas/probar_audio.py eco`
   Pregunta antes de bajar Whisper `small` (~486 MB) y la voz Piper (~63 MB); responde `s`.
   Di una frase: debe devolver «Has dicho: …» por los altavoces.
4. **Asistente completo:** necesita un modelo de Ollama o una clave desechable de OpenRouter en
   el almacén de claves. En NaranjOS **no hay backend de `keyring`** (ni gnome-keyring ni
   kwallet), así que `get_api_key` fallará hasta que instales uno; con Ollama local no hace falta.

## 4. Qué mirar
- ¿Corta bien al terminar de hablar (1 s de silencio) y no antes?
- ¿Se oye a sí mismo por los altavoces y se realimenta? Usa auriculares si pasa.
- ¿Transcribe bien «sí» y «no» a la confirmación? Es lo que protege las acciones con efectos.

## 5. Limpieza
```bash
sudo bash pruebas/borrar-usuario.sh
```
Pide escribir `BORRAR` y elimina el usuario y su `/home` (modelos incluidos).
